"""Background memory tasks: fact extraction and old-message summarization."""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from app import database
from app.services import llm_service

logger = logging.getLogger(__name__)

FACTS_EVERY = 30
SUMMARIZE_EVERY = 50
KEEP_RECENT_MESSAGES = 20
SUMMARIZE_THRESHOLD = 50


_JSON_BLOCK_RE = re.compile(r"\{[\s\S]*\}")


def _parse_json_lenient(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    match = _JSON_BLOCK_RE.search(raw)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def _stringify_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float, bool)):
        return str(value).strip()
    if isinstance(value, list):
        return ", ".join(str(v).strip() for v in value if v not in (None, ""))
    if isinstance(value, dict):
        return ", ".join(f"{k}: {v}" for k, v in value.items() if v not in (None, ""))
    return str(value).strip()


async def extract_facts(user_id: str, character_id: str) -> None:
    """Pull the last ~30 messages, ask the LLM for a strict-JSON summary,
    upsert every non-empty field into the `facts` collection."""
    try:
        recent = await database.get_history(user_id, character_id, limit=FACTS_EVERY)
        if not recent:
            return

        transcript = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in recent)
        prompt = (
            "Extract key facts about the USER from the conversation below. "
            "Return ONLY valid JSON, no commentary, no markdown fences. "
            "Use this exact schema (omit unknown values as empty strings or empty arrays):\n"
            "{\n"
            '  "name": "",\n'
            '  "age": "",\n'
            '  "job": "",\n'
            '  "hobbies": [],\n'
            '  "preferences": [],\n'
            '  "relationships": [],\n'
            '  "important_events": [],\n'
            '  "emotional_state": ""\n'
            "}\n\n"
            "CONVERSATION:\n"
            f"{transcript}\n\n"
            "JSON:"
        )
        raw = await llm_service.call_ollama(
            [{"role": "user", "content": prompt}],
            _label="extract_facts",
            temperature=0.2,
            num_predict=400,
        )
        data = _parse_json_lenient(raw)
        if not isinstance(data, dict):
            logger.warning("extract_facts: could not parse JSON from LLM response")
            return

        for key, value in data.items():
            text = _stringify_value(value)
            if not text:
                continue
            await database.save_fact(user_id, character_id, key, text)
        logger.info("extract_facts: saved %d fact(s) for user=%s character=%s", len(data), user_id, character_id)
    except Exception:
        logger.exception("extract_facts failed")


async def summarize_old_messages(user_id: str, character_id: str) -> None:
    """If we have more than SUMMARIZE_THRESHOLD messages, summarize the oldest
    chunk (everything beyond the most recent KEEP_RECENT_MESSAGES), save the
    summary, and delete those messages from the messages collection."""
    try:
        total = await database.get_message_count(user_id, character_id)
        if total <= SUMMARIZE_THRESHOLD:
            return

        # Fetch ALL messages (we need the oldest ones); chronological order.
        all_msgs, _ = await database.get_history_paginated(
            user_id, character_id, limit=total, before=None
        )
        if len(all_msgs) <= KEEP_RECENT_MESSAGES:
            return

        to_summarize = all_msgs[:-KEEP_RECENT_MESSAGES]
        if not to_summarize:
            return

        transcript = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in to_summarize)
        prompt = (
            "Summarize this conversation in 3 sentences. Focus on important events, "
            "emotions, and developments in the relationship. Write in third person.\n\n"
            f"{transcript}\n\nSUMMARY:"
        )
        summary = await llm_service.call_ollama(
            [{"role": "user", "content": prompt}],
            _label="summarize_old_messages",
            temperature=0.3,
            num_predict=220,
        )
        if not summary.strip():
            return

        message_range = f"messages 1..{len(to_summarize)} of {len(all_msgs)}"
        await database.save_summary(user_id, character_id, summary.strip(), message_range)
        deleted = await database.delete_old_messages(
            user_id, character_id, keep_recent=KEEP_RECENT_MESSAGES
        )
        logger.info(
            "summarize_old_messages: saved summary + deleted %d old message(s)", deleted
        )
    except Exception:
        logger.exception("summarize_old_messages failed")


async def maybe_run_memory_tasks(user_id: str, character_id: str) -> None:
    """Decide whether either background task should run and execute them.

    Intended to be scheduled via FastAPI BackgroundTasks AFTER the chat
    response has been sent.
    """
    try:
        count = await database.get_message_count(user_id, character_id)
    except Exception:
        logger.exception("maybe_run_memory_tasks: count failed")
        return

    if count > 0 and count % FACTS_EVERY == 0:
        await extract_facts(user_id, character_id)

    if count > SUMMARIZE_THRESHOLD and count % SUMMARIZE_EVERY == 0:
        await summarize_old_messages(user_id, character_id)
