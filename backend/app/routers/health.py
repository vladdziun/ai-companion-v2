"""Health check endpoint."""
from __future__ import annotations

from fastapi import APIRouter

from app.models.schemas import HealthResponse
from app.services import llm_provider_service, llm_service

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    active = await llm_provider_service.get_active_provider_key()
    ok = await llm_service.ping_active_provider()
    return HealthResponse(ollama_available=ok, active_provider=active)
