"""History pagination, start-conversation, and relationship endpoints."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from app import database
from app.models.schemas import (
    HistoryResponse,
    MessageOut,
    OpeningMessageResponse,
    RelationshipResponse,
)
from app.services import llm_service

router = APIRouter(prefix="/api/users", tags=["conversations"])


async def _resolve(user_id: str, companion_name: str) -> tuple[dict, dict]:
    user = await database.get_user(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="user not found")
    character = await database.get_character_by_name(companion_name)
    if not character:
        raise HTTPException(status_code=404, detail="companion not found")
    return user, character


def _msg_to_out(doc: dict) -> MessageOut:
    return MessageOut(
        id=doc["id"],
        role=doc["role"],
        content=doc["content"],
        created_at=doc["created_at"],
        image_base64=doc.get("image_base64"),
        image_seed=doc.get("image_seed"),
    )


@router.get(
    "/{user_id}/companions/{companion_name}/messages",
    response_model=HistoryResponse,
)
async def get_messages(
    user_id: str,
    companion_name: str,
    limit: int = Query(50, ge=1, le=200),
    before: str | None = Query(None, description="ISO 8601 timestamp"),
) -> HistoryResponse:
    _, character = await _resolve(user_id, companion_name)
    before_dt: datetime | None = None
    if before:
        try:
            before_dt = datetime.fromisoformat(before.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid 'before' timestamp")
    docs, has_more = await database.get_history_paginated(
        user_id, character["id"], limit=limit, before=before_dt
    )
    return HistoryResponse(messages=[_msg_to_out(d) for d in docs], has_more=has_more)


@router.post(
    "/{user_id}/companions/{companion_name}/start-conversation",
    response_model=OpeningMessageResponse,
)
async def start_conversation(user_id: str, companion_name: str) -> OpeningMessageResponse:
    _, character = await _resolve(user_id, companion_name)
    char_id = character["id"]
    opening = await llm_service.generate_opening_message(user_id, char_id)
    opening = opening.strip()
    if not opening:
        opening = f"Hey, it's {character['name']}. I'm glad you're here."
    await database.save_message(user_id, char_id, "assistant", opening)
    return OpeningMessageResponse(opening_message=opening)


@router.get(
    "/{user_id}/companions/{companion_name}/relationship",
    response_model=RelationshipResponse,
)
async def get_relationship(user_id: str, companion_name: str) -> RelationshipResponse:
    _, character = await _resolve(user_id, companion_name)
    rel = await database.get_relationship(user_id, character["id"])
    return RelationshipResponse(intimacy_level=rel.get("intimacy_level", 0))
