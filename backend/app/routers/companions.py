"""Character (companion) CRUD endpoints."""
from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from fastapi.responses import Response

from app import database
from app.models.schemas import Character, CharacterCreate, CharacterUpdate
from app.services import image_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/companions", tags=["companions"])


def _to_character(doc: dict) -> Character:
    return Character(**doc)


async def _maybe_regenerate_avatar(character_id: str) -> None:
    doc = await database.get_character(character_id)
    if not doc:
        return
    avatar = await image_service.generate_avatar(doc)
    if avatar:
        await database.set_character_avatar(character_id, avatar)


@router.get("", response_model=list[Character])
async def list_companions() -> list[Character]:
    docs = await database.get_all_characters()
    return [_to_character(d) for d in docs]


@router.get("/{name}", response_model=Character)
async def get_companion(name: str) -> Character:
    doc = await database.get_character_by_name(name)
    if not doc:
        raise HTTPException(status_code=404, detail="companion not found")
    return _to_character(doc)


@router.post("", response_model=Character, status_code=status.HTTP_201_CREATED)
async def create_companion(payload: CharacterCreate, background: BackgroundTasks) -> Character:
    existing = await database.get_character_by_name(payload.name)
    if existing:
        raise HTTPException(status_code=409, detail="a companion with that name already exists")
    doc = await database.create_character(payload.model_dump())
    background.add_task(_maybe_regenerate_avatar, doc["id"])
    return _to_character(doc)


@router.put("/{original_name}", response_model=Character)
async def update_companion(
    original_name: str,
    payload: CharacterUpdate,
    background: BackgroundTasks,
) -> Character:
    current = await database.get_character_by_name(original_name)
    if not current:
        raise HTTPException(status_code=404, detail="companion not found")

    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] != original_name:
        conflict = await database.get_character_by_name(updates["name"])
        if conflict and conflict["id"] != current["id"]:
            raise HTTPException(status_code=409, detail="another companion already uses that name")

    updated = await database.update_character(current["id"], updates)
    if not updated:
        raise HTTPException(status_code=500, detail="failed to update")

    prompt_changed = any(
        k in updates and updates[k] != current.get(k)
        for k in ("image_prompt_base", "appearance")
    )
    if prompt_changed:
        background.add_task(_maybe_regenerate_avatar, current["id"])

    return _to_character(updated)


@router.delete("/{name}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def delete_companion(name: str) -> Response:
    doc = await database.get_character_by_name(name)
    if not doc:
        raise HTTPException(status_code=404, detail="companion not found")
    await database.delete_character(doc["id"])
    return Response(status_code=status.HTTP_204_NO_CONTENT)
