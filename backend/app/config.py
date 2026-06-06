"""Application configuration loaded from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def _env(name: str, default: str | None = None) -> str | None:
    val = os.getenv(name, default)
    if val is None or val == "":
        return default
    return val


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class OllamaProvider:
    """A single LLM deployment (local Ollama, RunPod pod, or RunPod Serverless)."""
    key: str
    label: str
    base_url: str
    model: str
    api_key: str | None = None
    # "ollama" (default) or "runpod_serverless"
    api_format: str = "ollama"


@dataclass(frozen=True)
class Settings:
    # Mongo
    mongodb_uri: str = _env("MONGODB_URI", "mongodb://localhost:27017") or "mongodb://localhost:27017"
    database_name: str = _env("DATABASE_NAME", "ai_companion") or "ai_companion"

    # LLM
    default_provider: str = (_env("ACTIVE_LLM_PROVIDER", "runpod") or "runpod").lower()
    temperature: float = _env_float("LLM_TEMPERATURE", 0.8)
    num_predict: int = _env_int("LLM_NUM_PREDICT", 500)
    llm_timeout: int = _env_int("LLM_TIMEOUT_SECONDS", 60)

    # Image
    runpod_api_key: str | None = _env("RUNPOD_API_KEY")
    runpod_image_endpoint_id: str | None = _env("RUNPOD_IMAGE_ENDPOINT_ID")
    image_width: int = _env_int("IMAGE_WIDTH", 768)
    image_height: int = _env_int("IMAGE_HEIGHT", 1024)
    image_steps: int = _env_int("IMAGE_STEPS", 30)

    # CORS
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip() for o in (_env("CORS_ORIGINS", "http://localhost:3000") or "").split(",") if o.strip()
        )
    )

    providers: Dict[str, OllamaProvider] = field(default_factory=lambda: {
        "runpod": OllamaProvider(
            key="runpod",
            label="RunPod (70B)",
            base_url=(_env("OLLAMA_RUNPOD_URL", "") or "").rstrip("/"),
            model=_env("OLLAMA_RUNPOD_MODEL", "dolphin-llama3:70b") or "dolphin-llama3:70b",
            api_key=_env("OLLAMA_RUNPOD_API_KEY"),
        ),
        "local": OllamaProvider(
            key="local",
            label="Local Ollama",
            base_url=(_env("OLLAMA_LOCAL_URL", "http://localhost:11434") or "http://localhost:11434").rstrip("/"),
            model=_env("OLLAMA_LOCAL_MODEL", "dolphin-llama3:8b") or "dolphin-llama3:8b",
            api_key=_env("OLLAMA_LOCAL_API_KEY"),
        ),
        "serverless": OllamaProvider(
            key="serverless",
            label="RunPod Serverless (70B)",
            base_url=_env("RUNPOD_SERVERLESS_URL", "https://api.runpod.ai/v2/8kdgou1ss333i8") or "",
            model=_env("RUNPOD_SERVERLESS_MODEL", "dolphin-2.9-llama3-70b") or "dolphin-2.9-llama3-70b",
            api_key=_env("RUNPOD_API_KEY"),
            api_format="runpod_serverless",
        ),
    })


settings = Settings()
