"""CRUD round-trip tests."""
from __future__ import annotations

import pytest

from app import database


@pytest.mark.asyncio
async def test_character_crud(db):
    doc = await database.create_character({
        "name": "Test",
        "age": 22,
        "personality": "p",
        "backstory": "b",
        "appearance": "a",
        "speaking_style": "s",
        "nsfw_style": "n",
        "image_prompt_base": "img",
    })
    assert doc["id"]
    assert doc["avatar_url"] is None

    by_id = await database.get_character(doc["id"])
    assert by_id and by_id["name"] == "Test"

    by_name = await database.get_character_by_name("Test")
    assert by_name and by_name["id"] == doc["id"]

    updated = await database.update_character(doc["id"], {"age": 30})
    assert updated["age"] == 30

    await database.set_character_avatar(doc["id"], "BASE64DATA")
    refreshed = await database.get_character(doc["id"])
    assert refreshed["avatar_url"] == "BASE64DATA"

    deleted = await database.delete_character(doc["id"])
    assert deleted is True
    assert await database.get_character(doc["id"]) is None


@pytest.mark.asyncio
async def test_messages_history_and_count(db):
    user = await database.create_user("Vlad")
    char = await database.create_character({
        "name": "Aria", "age": 24, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "img",
    })
    uid, cid = user["user_id"], char["id"]

    for i in range(5):
        await database.save_message(uid, cid, "user", f"hi {i}")
        await database.save_message(uid, cid, "assistant", f"hey {i}")

    count = await database.get_message_count(uid, cid)
    assert count == 10

    history = await database.get_history(uid, cid, limit=4)
    assert len(history) == 4
    # Chronological order: oldest first
    assert history[0]["content"].startswith("hi") or history[0]["content"].startswith("hey")
    assert history[-1]["created_at"] >= history[0]["created_at"]

    paginated, has_more = await database.get_history_paginated(uid, cid, limit=6)
    assert len(paginated) == 6
    assert has_more is True


@pytest.mark.asyncio
async def test_facts_summaries_and_relationship(db):
    user = await database.create_user("Vlad")
    char = await database.create_character({
        "name": "Aria", "age": 24, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "img",
    })
    uid, cid = user["user_id"], char["id"]

    await database.save_fact(uid, cid, "name", "Vlad")
    await database.save_fact(uid, cid, "hobbies", "guitar, coding")
    facts = await database.get_facts(uid, cid)
    assert "name: Vlad" in facts and "guitar" in facts

    await database.save_summary(uid, cid, "They talked about music.", "1..10")
    summaries = await database.get_summaries(uid, cid)
    assert "music" in summaries and "1..10" in summaries

    level = await database.bump_intimacy(uid, cid, delta=2)
    assert level == 0  # score=2, below first threshold (3)
    level = await database.bump_intimacy(uid, cid, delta=10)
    assert level >= 2  # score=12, well past tier 2 (>=10)


@pytest.mark.asyncio
async def test_delete_old_messages_keeps_recent(db):
    user = await database.create_user("V")
    char = await database.create_character({
        "name": "X", "age": 22, "personality": "p", "backstory": "b",
        "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
        "image_prompt_base": "i",
    })
    uid, cid = user["user_id"], char["id"]
    for i in range(40):
        await database.save_message(uid, cid, "user", f"m{i}")
    deleted = await database.delete_old_messages(uid, cid, keep_recent=20)
    assert deleted == 20
    remaining = await database.get_message_count(uid, cid)
    assert remaining == 20
