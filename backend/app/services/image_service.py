"""Image generation via RunPod-hosted Juggernaut.

Simple v1: keyword-trigger detection on the user's message; on hit, build a
prompt from the character's `image_prompt_base` + appearance + a light hint
extracted from the user's message; POST to RunPod's serverless endpoint and
return the base64 PNG and seed.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


_IMAGE_KEYWORDS = (
    "show me", "show pic", "send me", "send pic", "send a pic",
    "selfie", "your face", "your body", "your photo", "your picture",
    "picture of you", "pic of you", "photo of you", "image of you",
    "snap", "snapshot",
)

_NEG_PROMPT_DEFAULT = (
    "lowres, blurry, deformed, bad anatomy, extra fingers, watermark, text, "
    "logo, signature, cropped, worst quality, low quality"
)


def should_generate_image(user_message: str) -> bool:
    if not user_message:
        return False
    msg = user_message.lower()
    return any(kw in msg for kw in _IMAGE_KEYWORDS)


def build_image_prompt(character: dict, user_message: str) -> str:
    base = (character.get("image_prompt_base") or "").strip()
    appearance = (character.get("appearance") or "").strip()
    hint = _extract_scene_hint(user_message)
    parts = [p for p in [base, appearance, hint] if p]
    return ", ".join(parts)


def _extract_scene_hint(user_message: str) -> str:
    """Tiny heuristic: pull common scene words from the user's message."""
    if not user_message:
        return ""
    msg = user_message.lower()
    hints = []
    for word, hint in {
        "beach": "at the beach, golden hour",
        "bed": "lying on a bed, soft lighting",
        "selfie": "selfie composition, looking at camera",
        "kitchen": "in a cozy kitchen",
        "gym": "at the gym, sportswear",
        "morning": "morning light, soft and warm",
        "night": "night scene, moody lighting",
        "smile": "warm smile",
    }.items():
        if word in msg:
            hints.append(hint)
    return ", ".join(hints)


async def generate_image(prompt: str) -> dict:
    """Call RunPod Juggernaut endpoint and return
    `{image_base64, image_seed, error}`."""
    if not settings.runpod_api_key or not settings.runpod_image_endpoint_id:
        return {"image_base64": None, "image_seed": None, "error": "RunPod image generation is not configured."}

    url = f"https://api.runpod.ai/v2/{settings.runpod_image_endpoint_id}/runsync"
    headers = {
        "Authorization": f"Bearer {settings.runpod_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "input": {
            "prompt": prompt,
            "negative_prompt": _NEG_PROMPT_DEFAULT,
            "width": settings.image_width,
            "height": settings.image_height,
            "num_inference_steps": settings.image_steps,
            "guidance_scale": 6.5,
        }
    }

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

            # If endpoint returned an async job id, poll for completion.
            if data.get("status") in {"IN_QUEUE", "IN_PROGRESS"} and data.get("id"):
                data = await _poll_runpod_job(client, headers, data["id"])
    except httpx.HTTPError as exc:
        logger.exception("RunPod image call failed")
        return {"image_base64": None, "image_seed": None, "error": f"image generation failed: {exc}"}

    return _extract_image_payload(data)


async def _poll_runpod_job(client: httpx.AsyncClient, headers: dict, job_id: str) -> dict:
    status_url = f"https://api.runpod.ai/v2/{settings.runpod_image_endpoint_id}/status/{job_id}"
    for _ in range(60):  # up to ~120s
        await asyncio.sleep(2.0)
        resp = await client.get(status_url, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        if data.get("status") in {"COMPLETED", "FAILED", "CANCELLED"}:
            return data
    return {"status": "TIMEOUT", "output": None}


def _extract_image_payload(data: dict) -> dict:
    """Best-effort extraction of base64 + seed from various RunPod template shapes."""
    if data.get("status") and data["status"] != "COMPLETED" and data["status"] != "succeeded":
        # `runsync` returns plain output; treat presence of `output` as success.
        if "output" not in data:
            return {"image_base64": None, "image_seed": None, "error": f"image job status: {data.get('status')}"}

    output = data.get("output")
    if output is None:
        return {"image_base64": None, "image_seed": None, "error": "RunPod returned empty output"}

    if isinstance(output, dict):
        img_b64 = (
            output.get("image_base64")
            or output.get("image")
            or output.get("image_url")  # may be a URL instead
        )
        seed = output.get("seed") or output.get("image_seed")
        return {"image_base64": img_b64, "image_seed": str(seed) if seed is not None else None, "error": None}

    if isinstance(output, list) and output:
        first = output[0]
        if isinstance(first, dict):
            return _extract_image_payload({"output": first, "status": "COMPLETED"})
        if isinstance(first, str):
            return {"image_base64": first, "image_seed": None, "error": None}

    if isinstance(output, str):
        return {"image_base64": output, "image_seed": None, "error": None}

    return {"image_base64": None, "image_seed": None, "error": "unexpected RunPod output shape"}


async def generate_avatar(character: dict) -> Optional[str]:
    """Generate an avatar from `image_prompt_base + appearance`. Returns
    base64 PNG or None if generation is not configured / fails. Used at seed
    time and after admin updates that change the prompt."""
    prompt = build_image_prompt(character, "")
    if not prompt:
        return None
    result = await generate_image(prompt)
    return result.get("image_base64")
