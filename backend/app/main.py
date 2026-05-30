"""FastAPI entrypoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import database
from app.characters.seed_characters import (
    backfill_missing_openers,
    backfill_missing_scenes,
    seed_if_empty,
)
from app.config import settings
from app.routers import admin, chat, companions, conversations, health, users

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
)
logger = logging.getLogger("ai_companion")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Connecting to MongoDB at %s (db=%s)", settings.mongodb_uri, settings.database_name)
    await database.connect_to_mongo()
    inserted = await seed_if_empty()
    if inserted:
        logger.info("Seeded %d companion(s) on first run", inserted)
    await backfill_missing_scenes()
    await backfill_missing_openers()
    logger.info("Default LLM provider: %s", settings.default_provider)
    try:
        yield
    finally:
        await database.close_mongo()
        logger.info("MongoDB connection closed")


app = FastAPI(title="AI Companion API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins) or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(users.router)
app.include_router(companions.router)
app.include_router(conversations.router)
app.include_router(chat.router)
app.include_router(admin.router)


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "AI Companion API", "version": "0.1.0"}
