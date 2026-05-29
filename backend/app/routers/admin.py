"""Admin endpoints: LLM provider switching."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.config import settings
from app.models.schemas import LLMProviderStatus, LLMProviderSwitch, ProviderInfo
from app.services import llm_provider_service

router = APIRouter(prefix="/api", tags=["admin"])


def _providers_info() -> dict[str, ProviderInfo]:
    return {
        key: ProviderInfo(
            key=p.key,
            label=p.label,
            model=p.model,
            base_url=p.base_url or "",
        )
        for key, p in settings.providers.items()
    }


@router.get("/llm-provider", response_model=LLMProviderStatus)
async def get_provider() -> LLMProviderStatus:
    active = await llm_provider_service.get_active_provider_key()
    return LLMProviderStatus(active=active, providers=_providers_info())


@router.post("/llm-provider", response_model=LLMProviderStatus)
async def switch_provider(payload: LLMProviderSwitch) -> LLMProviderStatus:
    try:
        await llm_provider_service.set_active_provider(payload.provider)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return LLMProviderStatus(active=payload.provider.lower(), providers=_providers_info())
