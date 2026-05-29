"""Shared pytest fixtures: swap the real Mongo client for mongomock-motor
so tests run without a running database."""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

# Make `app` importable regardless of cwd.
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

# Provide harmless defaults BEFORE importing app modules.
os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("DATABASE_NAME", "ai_companion_test")
os.environ.setdefault("ACTIVE_LLM_PROVIDER", "local")
os.environ.setdefault("OLLAMA_LOCAL_URL", "http://localhost:11434")
os.environ.setdefault("OLLAMA_RUNPOD_URL", "http://example.invalid")
os.environ.setdefault("RUNPOD_API_KEY", "")
os.environ.setdefault("RUNPOD_IMAGE_ENDPOINT_ID", "")

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402

from mongomock_motor import AsyncMongoMockClient  # noqa: E402

from app import database  # noqa: E402


@pytest_asyncio.fixture
async def db():
    """Fresh mongomock database per test."""
    client = AsyncMongoMockClient()
    database._client = client  # type: ignore[attr-defined]
    database._db = client["ai_companion_test"]  # type: ignore[attr-defined]
    await database._ensure_indexes()
    try:
        yield database._db
    finally:
        database._client = None  # type: ignore[attr-defined]
        database._db = None  # type: ignore[attr-defined]


@pytest.fixture
def anyio_backend():
    return "asyncio"
