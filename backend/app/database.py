"""MongoDB connection and CRUD helpers (motor / async)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

from app.config import settings


_client: Optional[AsyncIOMotorClient] = None
_db: Optional[AsyncIOMotorDatabase] = None


# ----- connection lifecycle -----

async def connect_to_mongo() -> None:
    global _client, _db
    _client = AsyncIOMotorClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)
    _db = _client[settings.database_name]
    await _ensure_indexes()


async def close_mongo() -> None:
    global _client, _db
    if _client is not None:
        _client.close()
    _client = None
    _db = None


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("MongoDB has not been initialized. Call connect_to_mongo() first.")
    return _db


async def _ensure_indexes() -> None:
    db = get_db()
    await db.characters.create_index("id", unique=True)
    await db.characters.create_index("name", unique=True)
    await db.users.create_index("user_id", unique=True)
    await db.messages.create_index([
        ("user_id", ASCENDING),
        ("character_id", ASCENDING),
        ("created_at", DESCENDING),
    ])
    await db.facts.create_index(
        [("user_id", ASCENDING), ("character_id", ASCENDING), ("key", ASCENDING)],
        unique=True,
    )
    await db.summaries.create_index([
        ("user_id", ASCENDING),
        ("character_id", ASCENDING),
        ("created_at", ASCENDING),
    ])
    await db.relationships.create_index(
        [("user_id", ASCENDING), ("character_id", ASCENDING)],
        unique=True,
    )


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ============================================================
# Characters
# ============================================================

async def get_character(character_id: str) -> Optional[dict]:
    return await get_db().characters.find_one({"id": character_id}, {"_id": 0})


async def get_character_by_name(name: str) -> Optional[dict]:
    return await get_db().characters.find_one({"name": name}, {"_id": 0})


async def get_all_characters() -> list[dict]:
    cursor = get_db().characters.find({}, {"_id": 0}).sort("name", ASCENDING)
    return [doc async for doc in cursor]


async def create_character(data: dict, avatar_url: Optional[str] = None) -> dict:
    doc = {**data, "id": str(uuid.uuid4()), "avatar_url": avatar_url}
    await get_db().characters.insert_one(doc)
    doc.pop("_id", None)
    return doc


async def update_character(character_id: str, updates: dict) -> Optional[dict]:
    clean = {k: v for k, v in updates.items() if v is not None}
    if not clean:
        return await get_character(character_id)
    await get_db().characters.update_one({"id": character_id}, {"$set": clean})
    return await get_character(character_id)


async def set_character_avatar(character_id: str, avatar_url: Optional[str]) -> None:
    await get_db().characters.update_one(
        {"id": character_id}, {"$set": {"avatar_url": avatar_url}}
    )


async def delete_character(character_id: str) -> bool:
    res = await get_db().characters.delete_one({"id": character_id})
    return res.deleted_count > 0


# ============================================================
# Users
# ============================================================

async def create_user(name: str) -> dict:
    doc = {"user_id": str(uuid.uuid4()), "name": name, "created_at": _now()}
    await get_db().users.insert_one(doc)
    doc.pop("_id", None)
    return doc


async def get_user(user_id: str) -> Optional[dict]:
    return await get_db().users.find_one({"user_id": user_id}, {"_id": 0})


# ============================================================
# Messages
# ============================================================

async def save_message(
    user_id: str,
    character_id: str,
    role: str,
    content: str,
    image_base64: Optional[str] = None,
    image_seed: Optional[str] = None,
    photo_meta: Optional[dict] = None,
) -> dict:
    doc = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "character_id": character_id,
        "role": role,
        "content": content,
        "image_base64": image_base64,
        "image_seed": image_seed,
        "photo_meta": photo_meta,
        "created_at": _now(),
    }
    await get_db().messages.insert_one(doc)
    doc.pop("_id", None)
    return doc


async def get_history(user_id: str, character_id: str, limit: int = 20) -> list[dict]:
    """Return last `limit` messages in chronological order."""
    cursor = (
        get_db().messages
        .find({"user_id": user_id, "character_id": character_id}, {"_id": 0})
        .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
        .limit(limit)
    )
    docs = [doc async for doc in cursor]
    docs.reverse()
    return docs


async def get_history_paginated(
    user_id: str,
    character_id: str,
    limit: int = 50,
    before: Optional[datetime] = None,
) -> tuple[list[dict], bool]:
    """Return messages older than `before` (or latest if None), chronological order.
    Also returns `has_more` flag."""
    query: dict[str, Any] = {"user_id": user_id, "character_id": character_id}
    if before is not None:
        query["created_at"] = {"$lt": before}
    cursor = (
        get_db().messages
        .find(query, {"_id": 0})
        .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
        .limit(limit + 1)
    )
    docs = [doc async for doc in cursor]
    has_more = len(docs) > limit
    if has_more:
        docs = docs[:limit]
    docs.reverse()
    return docs, has_more


async def get_message_count(user_id: str, character_id: str) -> int:
    return await get_db().messages.count_documents(
        {"user_id": user_id, "character_id": character_id}
    )


async def get_days_together(user_id: str, character_id: str) -> int:
    first = await get_db().messages.find_one(
        {"user_id": user_id, "character_id": character_id},
        {"created_at": 1, "_id": 0},
        sort=[("created_at", ASCENDING)],
    )
    if not first:
        return 0
    delta = _now() - first["created_at"].replace(tzinfo=timezone.utc) if first["created_at"].tzinfo is None else _now() - first["created_at"]
    return max(0, delta.days)


async def delete_old_messages(user_id: str, character_id: str, keep_recent: int = 20) -> int:
    """Delete all but the most recent `keep_recent` messages for the pair."""
    db = get_db()
    cursor = (
        db.messages
        .find({"user_id": user_id, "character_id": character_id}, {"_id": 0, "id": 1, "created_at": 1})
        .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
        .skip(keep_recent)
    )
    ids_to_delete = [doc["id"] async for doc in cursor]
    if not ids_to_delete:
        return 0
    res = await db.messages.delete_many({"id": {"$in": ids_to_delete}})
    return res.deleted_count


# ============================================================
# Facts
# ============================================================

async def save_fact(user_id: str, character_id: str, key: str, value: str) -> None:
    await get_db().facts.update_one(
        {"user_id": user_id, "character_id": character_id, "key": key},
        {"$set": {"value": value, "updated_at": _now()}},
        upsert=True,
    )


async def get_facts(user_id: str, character_id: str) -> str:
    """Return formatted multi-line string of facts (empty string if none)."""
    cursor = get_db().facts.find(
        {"user_id": user_id, "character_id": character_id},
        {"_id": 0, "key": 1, "value": 1},
    )
    items = [f"- {doc['key']}: {doc['value']}" async for doc in cursor]
    return "\n".join(items)


# ============================================================
# Summaries
# ============================================================

async def save_summary(user_id: str, character_id: str, summary: str, message_range: str) -> None:
    await get_db().summaries.insert_one({
        "user_id": user_id,
        "character_id": character_id,
        "summary": summary,
        "message_range": message_range,
        "created_at": _now(),
    })


async def get_summaries(user_id: str, character_id: str) -> str:
    cursor = (
        get_db().summaries
        .find({"user_id": user_id, "character_id": character_id}, {"_id": 0, "summary": 1, "message_range": 1})
        .sort("created_at", ASCENDING)
    )
    items = [f"[{doc['message_range']}] {doc['summary']}" async for doc in cursor]
    return "\n".join(items)


# ============================================================
# Relationships
# ============================================================

async def get_relationship(user_id: str, character_id: str) -> dict:
    doc = await get_db().relationships.find_one(
        {"user_id": user_id, "character_id": character_id}, {"_id": 0}
    )
    if not doc:
        return {"user_id": user_id, "character_id": character_id, "intimacy_level": 0, "intimacy_score": 0}
    doc.setdefault("intimacy_level", 0)
    return doc


async def bump_intimacy(user_id: str, character_id: str, delta: int = 1) -> int:
    """Increment the internal score and recompute the 0-5 level."""
    db = get_db()
    res = await db.relationships.find_one_and_update(
        {"user_id": user_id, "character_id": character_id},
        {"$inc": {"intimacy_score": delta}, "$setOnInsert": {"created_at": _now()}},
        upsert=True,
        return_document=True,
    )
    score = (res or {}).get("intimacy_score", delta)
    level = _score_to_level(score)
    await db.relationships.update_one(
        {"user_id": user_id, "character_id": character_id},
        {"$set": {"intimacy_level": level, "updated_at": _now()}},
    )
    return level


def _score_to_level(score: int) -> int:
    # Buckets aligned with relationship tiers in build_system_prompt.
    if score < 3:
        return 0
    if score < 6:
        return 1
    if score < 10:
        return 2
    if score < 15:
        return 3
    if score < 20:
        return 4
    return 5


# ============================================================
# App settings (active LLM provider, etc.)
# ============================================================

async def get_app_setting(key: str) -> Optional[str]:
    doc = await get_db().app_settings.find_one({"key": key}, {"_id": 0, "value": 1})
    return doc["value"] if doc else None


async def set_app_setting(key: str, value: str) -> None:
    await get_db().app_settings.update_one(
        {"key": key},
        {"$set": {"value": value, "updated_at": _now()}},
        upsert=True,
    )
