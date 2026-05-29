"""User identity endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app import database
from app.models.schemas import User, UserCreate

router = APIRouter(prefix="/api/users", tags=["users"])


@router.post("", response_model=User, status_code=status.HTTP_201_CREATED)
async def create_user(payload: UserCreate) -> User:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="name is required")
    user = await database.create_user(name)
    return User(**user)


@router.get("/{user_id}", response_model=User)
async def get_user(user_id: str) -> User:
    doc = await database.get_user(user_id)
    if not doc:
        raise HTTPException(status_code=404, detail="user not found")
    return User(**doc)
