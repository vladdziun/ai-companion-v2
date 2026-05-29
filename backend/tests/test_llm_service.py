"""LLM service: system prompt assembly + chat orchestration (mocked Ollama)."""
from __future__ import annotations

import pytest

from app import database
from app.services import llm_service


CHARACTER = {
    "id": "test-char-id",
    "name": "Aria",
    "age": 24,
    "personality": "Sweet and curious.",
    "backstory": "Indie bookstore worker.",
    "appearance": "Auburn hair.",
    "speaking_style": "Warm, soft, uses 'hey you'.",
    "nsfw_style": "Shy at first, builds slowly.",
    "image_prompt_base": "portrait, photorealistic",
}


def test_build_system_prompt_layers_for_new_relationship():
    prompt = llm_service.build_system_prompt(
        CHARACTER, "u1", "c1",
        message_count=5, days_together=0,
        facts_str="", summaries_str="",
    )
    assert "Aria" in prompt and "24" in prompt
    assert "Sweet and curious." in prompt
    assert "Indie bookstore worker." in prompt
    assert "Warm, soft" in prompt
    assert "Shy at first" in prompt
    assert "JUST MET" in prompt  # <20
    assert "Total messages exchanged: 5" in prompt
    assert "Days you have known each other: 0" in prompt
    assert "Stay in character" in prompt
    assert "Never call yourself an AI" in prompt
    # No facts/summaries blocks have content yet
    assert "have not learned specific facts yet" in prompt


def test_relationship_tiers():
    p0 = llm_service.build_system_prompt(CHARACTER, "u", "c", 5, 0, "", "", intimacy_level=0)
    assert "JUST MET" in p0
    p1 = llm_service.build_system_prompt(CHARACTER, "u", "c", 5, 0, "", "", intimacy_level=1)
    assert "GETTING COMFORTABLE" in p1
    p2 = llm_service.build_system_prompt(CHARACTER, "u", "c", 5, 0, "", "", intimacy_level=2)
    assert "CLOSE" in p2
    p3 = llm_service.build_system_prompt(CHARACTER, "u", "c", 5, 0, "", "", intimacy_level=3)
    assert "ROMANCE" in p3
    p4 = llm_service.build_system_prompt(CHARACTER, "u", "c", 5, 0, "", "", intimacy_level=4)
    assert "LOVERS" in p4
    p5 = llm_service.build_system_prompt(CHARACTER, "u", "c", 5, 0, "", "", intimacy_level=5)
    assert "DEEPLY CONNECTED" in p5


def test_facts_and_summaries_inserted_when_present():
    prompt = llm_service.build_system_prompt(
        CHARACTER, "u", "c",
        message_count=10, days_together=2,
        facts_str="- name: Vlad\n- hobbies: guitar",
        summaries_str="[1..20] They bonded over music.",
    )
    assert "WHAT YOU KNOW ABOUT THE USER" in prompt
    assert "Vlad" in prompt and "guitar" in prompt
    assert "PAST CONVERSATION SUMMARIES" in prompt
    assert "bonded over music" in prompt


@pytest.mark.asyncio
async def test_chat_once_persists_messages(db, monkeypatch):
    user = await database.create_user("Vlad")
    char = await database.create_character({
        "name": "Aria", "age": 24, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "img",
    })

    async def fake_call_ollama(messages, **overrides):
        # Sanity: messages array starts with system prompt
        assert messages[0]["role"] == "system"
        assert messages[-1]["role"] == "user"
        return "Hi babe!"

    monkeypatch.setattr(llm_service, "call_ollama", fake_call_ollama)

    reply = await llm_service.chat_once(user["user_id"], char["id"], "hello?")
    assert reply == "Hi babe!"

    history = await database.get_history(user["user_id"], char["id"], limit=10)
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == "hello?"
    assert history[1]["content"] == "Hi babe!"


@pytest.mark.asyncio
async def test_chat_stream_yields_chunks_and_persists(db, monkeypatch):
    user = await database.create_user("V")
    char = await database.create_character({
        "name": "Riley", "age": 26, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "img",
    })

    async def fake_stream(messages, **overrides):
        for word in ("Hey ", "you ", "there"):
            yield word

    monkeypatch.setattr(llm_service, "stream_ollama", fake_stream)

    chunks = []
    async for c in llm_service.chat_stream(user["user_id"], char["id"], "hi"):
        chunks.append(c)
    assert "".join(chunks) == "Hey you there"

    count = await database.get_message_count(user["user_id"], char["id"])
    history = await database.get_history(user["user_id"], char["id"], limit=10)
    roles = [m["role"] for m in history]
    contents = {m["role"]: m["content"] for m in history}
    assert count == 2, f"Expected 2 messages, got {count}: {history}"
    assert "user" in roles and "assistant" in roles
    assert contents["user"] == "hi"
    assert contents["assistant"] == "Hey you there"
