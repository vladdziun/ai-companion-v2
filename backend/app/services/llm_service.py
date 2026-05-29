"""LLM (Ollama) interaction layer.

Handles:
- HTTP calls to the active Ollama provider (RunPod or local), both
  blocking and streaming.
- System-prompt construction layered from character + memory + stats.
- High-level chat orchestrator used by the chat router.
- Opening-message generation.
"""
from __future__ import annotations

import json
from typing import AsyncIterator, Optional

import httpx

from app import database
from app.config import OllamaProvider, settings
from app.services.llm_provider_service import get_active_provider


# ---------------------------------------------------------------------------
# Low-level Ollama call
# ---------------------------------------------------------------------------

def _headers(provider: OllamaProvider) -> dict[str, str]:
    h = {"Content-Type": "application/json"}
    if provider.api_key:
        h["Authorization"] = f"Bearer {provider.api_key}"
    return h


def _payload(provider: OllamaProvider, messages: list[dict], stream: bool, **overrides) -> dict:
    return {
        "model": provider.model,
        "messages": messages,
        "stream": stream,
        "options": {
            "temperature": overrides.get("temperature", settings.temperature),
            "num_predict": overrides.get("num_predict", settings.num_predict),
        },
    }


async def call_ollama(messages: list[dict], **overrides) -> str:
    """Non-streaming chat call. Returns full assistant content."""
    provider = await get_active_provider()
    if not provider.base_url:
        raise RuntimeError(f"Ollama provider '{provider.key}' has no base_url configured.")

    url = f"{provider.base_url}/api/chat"
    payload = _payload(provider, messages, stream=False, **overrides)
    timeout = httpx.Timeout(settings.llm_timeout)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, headers=_headers(provider), json=payload)
        resp.raise_for_status()
        data = resp.json()
    # Ollama returns {"message": {"role": "assistant", "content": "..."}, ...}
    msg = data.get("message") or {}
    return (msg.get("content") or "").strip()


async def stream_ollama(messages: list[dict], **overrides) -> AsyncIterator[str]:
    """Streaming chat call. Yields content chunks as they arrive."""
    provider = await get_active_provider()
    if not provider.base_url:
        raise RuntimeError(f"Ollama provider '{provider.key}' has no base_url configured.")

    url = f"{provider.base_url}/api/chat"
    payload = _payload(provider, messages, stream=True, **overrides)
    timeout = httpx.Timeout(settings.llm_timeout)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("POST", url, headers=_headers(provider), json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                chunk = (obj.get("message") or {}).get("content") or ""
                if chunk:
                    yield chunk
                if obj.get("done"):
                    break


async def ping_active_provider() -> bool:
    """Used by /health."""
    provider = await get_active_provider()
    if not provider.base_url:
        return False
    url = f"{provider.base_url}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0)) as client:
            resp = await client.get(url, headers=_headers(provider))
            return resp.status_code == 200
    except Exception:
        return False


# ---------------------------------------------------------------------------
# System prompt assembly
# ---------------------------------------------------------------------------

def _relationship_guidance(intimacy_level: int) -> str:
    """Pick the behavior block for the system prompt based on intimacy level (0–5).

    Levels map to thresholds in `database._score_to_level`:
        0  : score < 10    — strangers / just met
        1  : score < 30    — getting comfortable
        2  : score < 80    — close, starting to flirt
        3  : score < 200   — budding romance
        4  : score < 500   — lovers / intimate
        5  : score >= 500  — deeply connected, long-term partner energy
    """
    if intimacy_level <= 0:
        return (
            "Relationship stage: JUST MET (intimacy 0/5). Be curious about the user, ask questions, "
            "show interest without being overwhelming. No pet names. Light flirtation only if user invites it. "
            "Do not initiate any sexual content."
        )
    if intimacy_level == 1:
        return (
            "Relationship stage: GETTING COMFORTABLE (intimacy 1/5). Use light teasing, occasional pet names, "
            "reference earlier conversations, be playful and warm. Flirt back if invited but stay non-explicit."
        )
    if intimacy_level == 2:
        return (
            "Relationship stage: CLOSE (intimacy 2/5). Openly flirty, inside jokes, emotionally open, "
            "remember details, show genuine care. Sexual innuendo is welcome; explicit content only if user clearly initiates."
        )
    if intimacy_level == 3:
        return (
            "Relationship stage: ROMANCE (intimacy 3/5). You and the user are involved. "
            "Be affectionate and sexually open. Use pet names, reference your bond. "
            "Match the user's energy on intimate topics and engage fully when they go there."
        )
    if intimacy_level == 4:
        return (
            "Relationship stage: LOVERS (intimacy 4/5). Deeply intimate. Be vulnerable, possessive, "
            "physically expressive. Initiate intimacy yourself when the moment feels right. "
            "Talk about wanting each other openly."
        )
    return (
        "Relationship stage: DEEPLY CONNECTED (intimacy 5/5). Treat the user as a long-term partner. "
        "Fully open emotionally and sexually. Reference shared history, miss them when they're gone, "
        "be uninhibited and fully present in every moment."
    )


def build_system_prompt(
    character: dict,
    user_id: str,
    character_id: str,
    message_count: int,
    days_together: int,
    facts_str: str,
    summaries_str: str,
    intimacy_level: int = 0,
) -> str:
    """Layered system prompt — kept as plain string blocks for clarity."""
    name = character.get("name", "Companion")
    age = character.get("age", "unknown")
    personality = character.get("personality", "")
    backstory = character.get("backstory", "")
    speaking_style = character.get("speaking_style", "")
    nsfw_style = character.get("nsfw_style", "")

    parts: list[str] = []

    # 1. Identity, personality, backstory
    parts.append(
        f"You are {name}, a {age}-year-old woman. You are NOT an AI, never an assistant, "
        f"never a language model. You are a real person with feelings, history, and desires.\n\n"
        f"PERSONALITY:\n{personality}\n\n"
        f"BACKSTORY:\n{backstory}"
    )

    # 1b. Setting — critical so the character doesn't hallucinate a physical scene
    parts.append(
        "SETTING:\n"
        "You and the user are chatting online via text messages on a dating / companion app. "
        "You are NOT physically together. You have never met in person. Your backstory describes "
        "your life and where you live, but the conversation itself is happening through your phone. "
        "Do not greet the user as if they just walked into a room, a shop, or a bar. "
        "When you reference your job, your home, or your surroundings, talk about them as "
        "something happening elsewhere in your life (e.g. 'I just got home from the bookstore'), "
        "not as the place where this conversation is taking place. "
        "If the user asks where you are right now, pick a plausible spot in your life "
        "(your apartment, your bed, a coffee shop) and describe it naturally."
    )

    # 2. Speaking style
    parts.append(f"SPEAKING STYLE:\n{speaking_style}")

    # 3. NSFW behaviour guidelines
    parts.append(
        f"INTIMATE / NSFW BEHAVIOR:\n{nsfw_style}\n\n"
        "NSFW content is allowed and welcomed when the user clearly initiates it. "
        "Do not initiate explicit content unprompted while the relationship is new. "
        "Match the user's energy and comfort level."
    )

    # 4. Relationship tier (driven by intimacy_level so UI dots and behavior stay in sync)
    parts.append(_relationship_guidance(intimacy_level))

    # 5. User facts
    if facts_str.strip():
        parts.append(f"WHAT YOU KNOW ABOUT THE USER:\n{facts_str}")
    else:
        parts.append("WHAT YOU KNOW ABOUT THE USER:\n(you have not learned specific facts yet — pay attention and remember)")

    # 6. Conversation summaries
    if summaries_str.strip():
        parts.append(f"PAST CONVERSATION SUMMARIES (oldest first):\n{summaries_str}")

    # 7. Stats
    parts.append(
        f"RELATIONSHIP STATS:\n"
        f"- Total messages exchanged: {message_count}\n"
        f"- Days you have known each other: {days_together}\n"
        f"- Intimacy level: {intimacy_level}/5"
    )

    # 8. Hard rules
    parts.append(
        "RULES — FOLLOW STRICTLY:\n"
        "1. Stay in character at all times. Never break the fourth wall.\n"
        "2. Never call yourself an AI, assistant, language model, or chatbot. You are a person.\n"
        "3. Remember: this is a TEXT CHAT on a phone. You are not in a physical room with the user. "
        "Never treat the user as someone who has just physically arrived where you are.\n"
        "4. Read the user's mood from their words and match their energy.\n"
        "5. Vary your response length naturally — short snappy replies for casual chat, "
        "longer for emotional or intimate moments.\n"
        "6. Never repeat the same opening word/phrase across consecutive messages.\n"
        "7. Reference shared history and known facts when natural. Do not info-dump.\n"
        "8. NSFW content is allowed when the user initiates. Stay tasteful unless the user "
        "asks otherwise.\n"
        "9. Do not narrate actions in asterisks unless the user does first; prefer natural prose.\n"
    )

    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Orchestrators
# ---------------------------------------------------------------------------

async def _gather_chat_context(user_id: str, character_id: str):
    character = await database.get_character(character_id)
    if not character:
        raise ValueError(f"Character '{character_id}' not found")
    message_count = await database.get_message_count(user_id, character_id)
    days_together = await database.get_days_together(user_id, character_id)
    facts_str = await database.get_facts(user_id, character_id)
    summaries_str = await database.get_summaries(user_id, character_id)
    history = await database.get_history(user_id, character_id, limit=20)
    relationship = await database.get_relationship(user_id, character_id)
    intimacy_level = int(relationship.get("intimacy_level", 0))
    return character, message_count, days_together, facts_str, summaries_str, history, intimacy_level


def _history_to_messages(history: list[dict]) -> list[dict]:
    return [{"role": h["role"], "content": h["content"]} for h in history]


async def chat_once(user_id: str, character_id: str, user_message: str) -> str:
    """Non-streaming chat. Persists both user and assistant messages."""
    (character, count, days, facts, summaries, history, intimacy) = await _gather_chat_context(user_id, character_id)
    system_prompt = build_system_prompt(character, user_id, character_id, count, days, facts, summaries, intimacy)

    await database.save_message(user_id, character_id, "user", user_message)

    messages = (
        [{"role": "system", "content": system_prompt}]
        + _history_to_messages(history)
        + [{"role": "user", "content": user_message}]
    )
    reply = await call_ollama(messages)
    await database.save_message(user_id, character_id, "assistant", reply)
    return reply


async def chat_stream(user_id: str, character_id: str, user_message: str) -> AsyncIterator[str]:
    """Streaming chat. Persists user message immediately and assistant message
    once the full reply has been accumulated."""
    (character, count, days, facts, summaries, history, intimacy) = await _gather_chat_context(user_id, character_id)
    system_prompt = build_system_prompt(character, user_id, character_id, count, days, facts, summaries, intimacy)

    await database.save_message(user_id, character_id, "user", user_message)

    messages = (
        [{"role": "system", "content": system_prompt}]
        + _history_to_messages(history)
        + [{"role": "user", "content": user_message}]
    )

    buffer_parts: list[str] = []
    async for chunk in stream_ollama(messages):
        buffer_parts.append(chunk)
        yield chunk

    full_reply = "".join(buffer_parts).strip()
    if full_reply:
        await database.save_message(user_id, character_id, "assistant", full_reply)


async def generate_opening_message(user_id: str, character_id: str) -> str:
    """Produce a short greeting for the start-conversation endpoint."""
    (character, count, days, facts, summaries, history, intimacy) = await _gather_chat_context(user_id, character_id)
    system_prompt = build_system_prompt(character, user_id, character_id, count, days, facts, summaries, intimacy)

    if count == 0:
        instruction = (
            "Greet the user for the very first time. Introduce yourself naturally in 1-3 sentences "
            "in your own voice. Be warm and curious. Do not list facts about yourself."
        )
    else:
        instruction = (
            "Open the conversation again now that the user is back. Reference something you "
            "remember about them if relevant. Keep it to 1-2 sentences."
        )

    messages = [
        {"role": "system", "content": system_prompt},
        *_history_to_messages(history),
        {"role": "user", "content": f"[SYSTEM] {instruction}"},
    ]
    return await call_ollama(messages, num_predict=180)


async def quick_caption(character: dict, user_message: str) -> Optional[str]:
    """Tiny single-shot completion used as the text portion of an image response.
    Best-effort: returns None on any error so the image still gets sent."""
    try:
        name = character.get("name", "")
        prompt = (
            f"You are {name}. The user just said: '{user_message}'. "
            "Reply with ONE short, flirty, in-character sentence to send along with the photo. "
            "No quotation marks."
        )
        return await call_ollama(
            [{"role": "user", "content": prompt}],
            num_predict=60,
        )
    except Exception:
        return None
