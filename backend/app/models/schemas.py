"""Pydantic models for request/response payloads and DB documents."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


# ---------- Characters ----------

class CharacterBase(BaseModel):
    name: str
    age: int = Field(ge=18, le=120)
    personality: str
    backstory: str
    appearance: str
    speaking_style: str
    nsfw_style: str
    image_prompt_base: str
    scene: Optional[str] = None
    opener_messages: Optional[list[str]] = None


class CharacterCreate(CharacterBase):
    pass


class CharacterUpdate(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = Field(default=None, ge=18, le=120)
    personality: Optional[str] = None
    backstory: Optional[str] = None
    appearance: Optional[str] = None
    speaking_style: Optional[str] = None
    nsfw_style: Optional[str] = None
    image_prompt_base: Optional[str] = None
    scene: Optional[str] = None
    opener_messages: Optional[list[str]] = None


class Character(CharacterBase):
    id: str
    avatar_url: Optional[str] = None  # base64 PNG data URL or null


# ---------- Users ----------

class UserCreate(BaseModel):
    name: str


class User(BaseModel):
    user_id: str
    name: str
    created_at: datetime


# ---------- Messages ----------

Role = Literal["user", "assistant"]


class MessageOut(BaseModel):
    id: str
    role: Role
    content: str
    created_at: datetime
    image_base64: Optional[str] = None
    image_seed: Optional[str] = None
    photo_meta: Optional[dict] = None


class HistoryResponse(BaseModel):
    messages: list[MessageOut]
    has_more: bool


# ---------- Chat ----------

class ChatRequest(BaseModel):
    message: str


class ChatImageResponse(BaseModel):
    message: str
    image_base64: Optional[str] = None
    image_seed: Optional[str] = None
    has_image: bool = True
    error: Optional[str] = None


class OpeningMessageResponse(BaseModel):
    # List of opener messages (1 if LLM-generated, multiple if pre-authored).
    # `opening_message` is kept for backwards-compat — always the first item.
    opening_messages: list[str]
    opening_message: str


class RelationshipResponse(BaseModel):
    intimacy_level: int = Field(ge=0, le=5)


# ---------- Provider switching ----------

class ProviderInfo(BaseModel):
    key: str
    label: str
    model: str
    base_url: str


class LLMProviderStatus(BaseModel):
    active: str
    providers: dict[str, ProviderInfo]


class LLMProviderSwitch(BaseModel):
    provider: str


# ---------- Health ----------

class HealthResponse(BaseModel):
    ollama_available: bool
    active_provider: str
