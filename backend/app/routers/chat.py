"""Chat endpoint with dual response mode:
- SSE (text/event-stream) for streaming text replies
- JSON (application/json) when an image is generated alongside the reply
"""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

from app import database
from app.models.schemas import ChatRequest
from app.services import image_service, llm_service, memory_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])


def _classify_nsfw(text: str) -> bool:
    t = text.lower()
    return any(w in t for w in ("kiss", "naked", "nude", "sex", "fuck", "horny", "moan", "touch me"))


async def _bump_intimacy_for(user_id: str, character_id: str, user_msg: str) -> None:
    delta = 1
    if _classify_nsfw(user_msg):
        delta += 2
    await database.bump_intimacy(user_id, character_id, delta=delta)


@router.post("/{user_id}/{companion_name}")
async def chat(
    user_id: str,
    companion_name: str,
    payload: ChatRequest,
    background: BackgroundTasks,
):
    user = await database.get_user(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="user not found")

    character = await database.get_character_by_name(companion_name)
    if not character:
        raise HTTPException(status_code=404, detail="companion not found")

    message = (payload.message or "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="message is required")

    char_id = character["id"]

    # ----- Image branch -----
    if image_service.should_generate_image(message):
        prompt = image_service.build_image_prompt(character, message)

        caption_task = asyncio.create_task(llm_service.quick_caption(character, message))
        image_task = asyncio.create_task(image_service.generate_image(prompt))

        # Persist the user message first so it's reflected in history
        await database.save_message(user_id, char_id, "user", message)

        caption, image_result = await asyncio.gather(caption_task, image_task, return_exceptions=False)
        image_b64 = image_result.get("image_base64")
        image_seed = image_result.get("image_seed")
        error = image_result.get("error")

        reply_text = caption or (f"Here's something for you 💕" if image_b64 else "I couldn't snap a pic right now, sorry babe.")

        await database.save_message(
            user_id, char_id, "assistant", reply_text,
            image_base64=image_b64, image_seed=image_seed,
        )

        background.add_task(_bump_intimacy_for, user_id, char_id, message)
        background.add_task(memory_service.maybe_run_memory_tasks, user_id, char_id)

        return JSONResponse({
            "message": reply_text,
            "image_base64": image_b64,
            "image_seed": image_seed,
            "has_image": bool(image_b64),
            "error": error,
        })

    # ----- Text streaming branch -----
    async def event_stream():
        photo_data = None
        try:
            async for event_type, payload in llm_service.chat_stream(user_id, char_id, message):
                if event_type == "text":
                    yield f"data: {json.dumps({'text': payload, 'done': False})}\n\n"
                elif event_type == "split":
                    yield f"data: {json.dumps({'split': True, 'done': False})}\n\n"
                elif event_type == "photo":
                    photo_data = json.loads(payload)

            done_event = {"text": "", "done": True}
            if photo_data:
                done_event["photo_meta"] = photo_data
            yield f"data: {json.dumps(done_event)}\n\n"
        except Exception as exc:
            logger.exception("chat_stream failed")
            yield f"data: {json.dumps({'text': f'[error: {exc}]', 'done': True})}\n\n"

    background.add_task(_bump_intimacy_for, user_id, char_id, message)
    background.add_task(memory_service.maybe_run_memory_tasks, user_id, char_id)

    return StreamingResponse(event_stream(), media_type="text/event-stream")
