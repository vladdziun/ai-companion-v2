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

    # New contract: chat_stream yields (event_type, payload) tuples.
    text_chunks = []
    split_count = 0
    async for event_type, payload in llm_service.chat_stream(user["user_id"], char["id"], "hi"):
        if event_type == "text":
            text_chunks.append(payload)
        elif event_type == "split":
            split_count += 1

    assert "".join(text_chunks) == "Hey you there"
    assert split_count == 0, "no split delimiter in reply, should be 0 splits"

    count = await database.get_message_count(user["user_id"], char["id"])
    history = await database.get_history(user["user_id"], char["id"], limit=10)
    roles = [m["role"] for m in history]
    contents = {m["role"]: m["content"] for m in history}
    assert count == 2, f"Expected 2 messages, got {count}: {history}"
    assert "user" in roles and "assistant" in roles
    assert contents["user"] == "hi"
    assert contents["assistant"] == "Hey you there"


@pytest.mark.asyncio
async def test_chat_stream_splits_into_multiple_bubbles(db, monkeypatch):
    """LLM uses `\\n---\\n` to break a reply into 3 stacked bubbles."""
    user = await database.create_user("V2")
    char = await database.create_character({
        "name": "Splitty", "age": 26, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "img",
    })

    # Simulate LLM emitting three chunks with our delimiter on its own line.
    async def fake_stream(messages, **overrides):
        for piece in ("first message ", "here\n---\nsecond ", "one\n---\nthird"):
            yield piece

    monkeypatch.setattr(llm_service, "stream_ollama", fake_stream)

    text_chunks = []
    split_events = 0
    async for event_type, payload in llm_service.chat_stream(user["user_id"], char["id"], "hi"):
        if event_type == "text":
            text_chunks.append(payload)
        elif event_type == "split":
            split_events += 1

    assert split_events == 2, f"expected 2 splits between 3 bubbles, got {split_events}"

    # 3 separate assistant messages persisted (plus the 1 user message = 4 total).
    history = await database.get_history(user["user_id"], char["id"], limit=10)
    assistant_msgs = [m["content"] for m in history if m["role"] == "assistant"]
    assert len(assistant_msgs) == 3
    assert assistant_msgs[0].strip() == "first message here"
    assert assistant_msgs[1].strip() == "second one"
    assert assistant_msgs[2].strip() == "third"


@pytest.mark.asyncio
async def test_chat_stream_treats_blank_lines_as_splits(db, monkeypatch):
    """A reply with blank lines between paragraphs splits into separate bubbles."""
    user = await database.create_user("V3")
    char = await database.create_character({
        "name": "ParaSplitter", "age": 26, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "img",
    })

    # LLM writes 3 paragraphs separated by blank lines (the natural way).
    async def fake_stream(messages, **overrides):
        for piece in (
            "I don't do 'hi's. ",
            "You're gonna have to do better than that.\n\n",
            "And no, I'm not here.",
            "\n\nYou gonna make it worth my while?",
        ):
            yield piece

    monkeypatch.setattr(llm_service, "stream_ollama", fake_stream)

    split_events = 0
    async for event_type, payload in llm_service.chat_stream(user["user_id"], char["id"], "hi"):
        if event_type == "split":
            split_events += 1

    assert split_events == 2, f"expected 2 splits between 3 paragraphs, got {split_events}"

    history = await database.get_history(user["user_id"], char["id"], limit=10)
    assistant_msgs = [m["content"] for m in history if m["role"] == "assistant"]
    assert len(assistant_msgs) == 3
    assert "do better" in assistant_msgs[0]
    assert "not here" in assistant_msgs[1]
    assert "make it worth" in assistant_msgs[2]


@pytest.mark.asyncio
async def test_chat_stream_keeps_single_line_breaks_in_one_bubble(db, monkeypatch):
    """Single newlines within a message stay in one bubble (cohesive text)."""
    user = await database.create_user("V4")
    char = await database.create_character({
        "name": "Cohesive", "age": 26, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "img",
    })

    async def fake_stream(messages, **overrides):
        # Note: single \n, not blank line. Should stay together.
        for piece in ("line one\n", "line two\n", "line three"):
            yield piece

    monkeypatch.setattr(llm_service, "stream_ollama", fake_stream)

    split_events = 0
    async for event_type, payload in llm_service.chat_stream(user["user_id"], char["id"], "hi"):
        if event_type == "split":
            split_events += 1

    assert split_events == 0, "single line breaks should not split"
    history = await database.get_history(user["user_id"], char["id"], limit=10)
    assistant_msgs = [m["content"] for m in history if m["role"] == "assistant"]
    assert len(assistant_msgs) == 1
    assert assistant_msgs[0] == "line one\nline two\nline three"


@pytest.mark.asyncio
async def test_chat_stream_caps_bubbles_at_max(db, monkeypatch):
    """Even if model emits 5 paragraphs, we only send at most _MAX_BUBBLES_PER_REPLY."""
    user = await database.create_user("V5")
    char = await database.create_character({
        "name": "Capper", "age": 26, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "img",
    })

    # 5 paragraphs separated by blank lines.
    async def fake_stream(messages, **overrides):
        text = "one\n\ntwo\n\nthree\n\nfour\n\nfive"
        for ch in text:  # stream char by char to stress the buffer
            yield ch

    monkeypatch.setattr(llm_service, "stream_ollama", fake_stream)

    split_events = 0
    async for event_type, payload in llm_service.chat_stream(user["user_id"], char["id"], "hi"):
        if event_type == "split":
            split_events += 1

    # Cap is 3 bubbles \u2192 max 2 splits.
    assert split_events == llm_service._MAX_BUBBLES_PER_REPLY - 1
    history = await database.get_history(user["user_id"], char["id"], limit=10)
    assistant_msgs = [m["content"] for m in history if m["role"] == "assistant"]
    assert len(assistant_msgs) == llm_service._MAX_BUBBLES_PER_REPLY
    # Last bubble should contain the merged tail ("three\n\nfour\n\nfive").
    assert "three" in assistant_msgs[-1]
    assert "four" in assistant_msgs[-1]
    assert "five" in assistant_msgs[-1]
