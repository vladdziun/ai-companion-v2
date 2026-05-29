"""Memory service: JSON extraction tolerance, summarization thresholds."""
from __future__ import annotations

import pytest

from app import database
from app.services import memory_service


@pytest.mark.asyncio
async def test_extract_facts_parses_and_persists(db, monkeypatch):
    user = await database.create_user("V")
    char = await database.create_character({
        "name": "X", "age": 22, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "i",
    })
    uid, cid = user["user_id"], char["id"]
    for i in range(4):
        await database.save_message(uid, cid, "user", f"u{i}")
        await database.save_message(uid, cid, "assistant", f"a{i}")

    async def fake_call(messages, **kw):
        # The model wraps JSON in markdown fence — lenient parser must cope.
        return (
            "Sure! Here you go:\n```json\n"
            '{"name": "Vlad", "age": "31", "job": "engineer", '
            '"hobbies": ["guitar", "coding"], "preferences": [], '
            '"relationships": "", "important_events": [], "emotional_state": "happy"}'
            "\n```"
        )

    from app.services import llm_service
    monkeypatch.setattr(llm_service, "call_ollama", fake_call)

    await memory_service.extract_facts(uid, cid)
    facts = await database.get_facts(uid, cid)
    assert "name: Vlad" in facts
    assert "hobbies: guitar, coding" in facts
    assert "emotional_state: happy" in facts
    # Empty values should be skipped.
    assert "preferences" not in facts
    assert "relationships" not in facts


@pytest.mark.asyncio
async def test_summarize_only_runs_above_threshold(db, monkeypatch):
    user = await database.create_user("V")
    char = await database.create_character({
        "name": "X", "age": 22, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "i",
    })
    uid, cid = user["user_id"], char["id"]

    # Below threshold — no-op.
    for i in range(20):
        await database.save_message(uid, cid, "user", f"m{i}")

    called = {"n": 0}

    async def fake_call(messages, **kw):
        called["n"] += 1
        return "They chatted. He liked her. She invited him to coffee."

    from app.services import llm_service
    monkeypatch.setattr(llm_service, "call_ollama", fake_call)

    await memory_service.summarize_old_messages(uid, cid)
    assert called["n"] == 0
    assert await database.get_message_count(uid, cid) == 20

    # Above threshold — should summarize and prune.
    for i in range(40):
        await database.save_message(uid, cid, "user", f"m{i}")
    assert await database.get_message_count(uid, cid) == 60

    await memory_service.summarize_old_messages(uid, cid)
    assert called["n"] == 1
    remaining = await database.get_message_count(uid, cid)
    assert remaining == memory_service.KEEP_RECENT_MESSAGES

    summaries = await database.get_summaries(uid, cid)
    assert "coffee" in summaries


@pytest.mark.asyncio
async def test_maybe_run_memory_tasks_gating(db, monkeypatch):
    user = await database.create_user("V")
    char = await database.create_character({
        "name": "X", "age": 22, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "i",
    })
    uid, cid = user["user_id"], char["id"]

    calls = {"extract": 0, "summarize": 0}

    async def fake_extract(u, c):
        calls["extract"] += 1

    async def fake_summarize(u, c):
        calls["summarize"] += 1

    monkeypatch.setattr(memory_service, "extract_facts", fake_extract)
    monkeypatch.setattr(memory_service, "summarize_old_messages", fake_summarize)

    # Count = 5 -> neither runs.
    for _ in range(5):
        await database.save_message(uid, cid, "user", "x")
    await memory_service.maybe_run_memory_tasks(uid, cid)
    assert calls == {"extract": 0, "summarize": 0}

    # Bring count to 30 -> extract should run once.
    for _ in range(25):
        await database.save_message(uid, cid, "user", "x")
    await memory_service.maybe_run_memory_tasks(uid, cid)
    assert calls["extract"] == 1
    assert calls["summarize"] == 0

    # Bring count to 100 -> both should fire (100 % 30 != 0 actually — pick 90).
    for _ in range(60):  # 30 + 60 = 90
        await database.save_message(uid, cid, "user", "x")
    await memory_service.maybe_run_memory_tasks(uid, cid)
    # 90 % 30 == 0  -> extract again
    assert calls["extract"] == 2
    # 90 > 50 and 90 % 50 != 0  -> summarize should NOT fire here
    assert calls["summarize"] == 0

    # Now count = 100 -> summarize should fire (100 % 50 == 0)
    for _ in range(10):
        await database.save_message(uid, cid, "user", "x")
    await memory_service.maybe_run_memory_tasks(uid, cid)
    assert calls["summarize"] == 1
