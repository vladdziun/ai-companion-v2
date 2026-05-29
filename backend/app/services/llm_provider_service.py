"""Active-LLM-provider lookup + persistence in `app_settings`."""
from __future__ import annotations

from app import database
from app.config import OllamaProvider, settings


_PROVIDER_KEY = "active_llm_provider"


async def get_active_provider_key() -> str:
    stored = await database.get_app_setting(_PROVIDER_KEY)
    key = (stored or settings.default_provider).lower()
    if key not in settings.providers:
        key = settings.default_provider
    return key


async def get_active_provider() -> OllamaProvider:
    key = await get_active_provider_key()
    return settings.providers[key]


async def set_active_provider(key: str) -> OllamaProvider:
    key = key.lower()
    if key not in settings.providers:
        raise ValueError(f"Unknown provider '{key}'. Known: {list(settings.providers)}")
    await database.set_app_setting(_PROVIDER_KEY, key)
    return settings.providers[key]
