"""Chat router: SSE for text, JSON for image, image trigger detection."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app import database
from app.main import app
from app.services import image_service, llm_service, memory_service


@pytest.fixture
def client(db, monkeypatch):
    # No-op background memory work to keep tests deterministic.
    async def noop(*args, **kwargs):
        return None
    monkeypatch.setattr(memory_service, "maybe_run_memory_tasks", noop)
    return TestClient(app)


def _make_user_and_char():
    import asyncio
    async def run():
        user = await database.create_user("V")
        char = await database.create_character({
            "name": "Aria", "age": 24, "personality": "p", "backstory": "b",
            "appearance": "a", "speaking_style": "s", "nsfw_style": "n",
            "image_prompt_base": "img",
        })
        return user["user_id"], char["name"]
    return asyncio.get_event_loop().run_until_complete(run())


@pytest.mark.asyncio
async def test_image_trigger_detection():
    assert image_service.should_generate_image("Show me a selfie please") is True
    assert image_service.should_generate_image("send me a pic") is True
    assert image_service.should_generate_image("How was your day?") is False


def test_chat_text_returns_sse(client, monkeypatch):
    uid, name = _make_user_and_char()

    async def fake_stream(messages, **kw):
        for w in ("hi", " babe"):
            yield w
    monkeypatch.setattr(llm_service, "stream_ollama", fake_stream)

    with client.stream("POST", f"/api/chat/{uid}/{name}", json={"message": "hey"}) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        body = "".join(resp.iter_text())

    events = [json.loads(line[len("data: "):]) for line in body.splitlines() if line.startswith("data: ")]
    assert events[-1]["done"] is True
    assert "".join(e.get("text", "") for e in events) == "hi babe"


def test_chat_image_returns_json(client, monkeypatch):
    uid, name = _make_user_and_char()

    async def fake_image_call(prompt):
        return {"image_base64": "ZmFrZQ==", "image_seed": "42", "error": None}
    async def fake_caption(character, msg):
        return "here's your pic"

    monkeypatch.setattr(image_service, "generate_image", fake_image_call)
    monkeypatch.setattr(llm_service, "quick_caption", fake_caption)

    resp = client.post(f"/api/chat/{uid}/{name}", json={"message": "show me a selfie"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    body = resp.json()
    assert body["has_image"] is True
    assert body["image_base64"] == "ZmFrZQ=="
    assert body["image_seed"] == "42"
    assert "pic" in body["message"]


def test_chat_404_on_unknown_user(client):
    resp = client.post("/api/chat/no-such-user/Aria", json={"message": "hi"})
    assert resp.status_code == 404
