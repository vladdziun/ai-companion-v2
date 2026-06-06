"""Parse and strip [PHOTO: tier=N, mood=X] tags from LLM output.

Two public components:
- parse_and_strip()  — batch regex, used as safety net on full replies before persistence
- PhotoTagFilter     — streaming char-by-char filter, prevents tags from ever reaching the user
"""
from __future__ import annotations

import logging
import re
from typing import Optional

logger = logging.getLogger("ai_companion.photo_tag")

_TAG_RE = re.compile(
    r"\[PHOTO:\s*tier\s*=\s*(\d)\s*,\s*mood\s*=\s*(\w+)\s*\]",
    re.IGNORECASE,
)

VALID_MOODS = {"casual", "flirty", "sleepy", "sexy", "explicit"}
PLACEHOLDER_URL = "/cdn/placeholder.jpg"


def _build_meta(tier: int, mood: str) -> dict:
    return {
        "tier": max(0, min(tier, 5)),
        "mood": mood if mood in VALID_MOODS else "casual",
        "url": PLACEHOLDER_URL,
        "placeholder": True,
    }


def parse_and_strip(text: str) -> tuple[str, Optional[dict]]:
    """Strip ALL [PHOTO: ...] tags from text. Use first tag for metadata."""
    matches = list(_TAG_RE.finditer(text))
    if not matches:
        return text, None

    first = matches[0]
    tier = int(first.group(1))
    mood = first.group(2).lower()
    if mood not in VALID_MOODS:
        logger.warning("Invalid mood '%s' in photo tag, defaulting to 'casual'", mood)

    cleaned = _TAG_RE.sub("", text).strip()
    cleaned = re.sub(r"  +", " ", cleaned)

    meta = _build_meta(tier, mood)
    logger.info("Parsed photo tag: tier=%d, mood=%s (stripped %d tags)", meta["tier"], meta["mood"], len(matches))
    return cleaned, meta


class PhotoTagFilter:
    """Streaming filter that intercepts [PHOTO: tier=N, mood=X] tags.

    Sits between stream_ollama() and the bubble-split logic. Holds back text
    when '[' is seen; swallows the tag silently if it matches, or flushes as
    regular text if it doesn't. Same hold-back pattern as _safe_emit_cut().
    """

    _MAX_HOLD = 50  # "[PHOTO: tier=5, mood=explicit]" is 31 chars + tolerance

    def __init__(self):
        self._hold: str = ""
        self._buffering: bool = False
        self.photo_meta: Optional[dict] = None

    def feed(self, chunk: str) -> str:
        """Process a chunk. Returns text safe to emit (may be empty)."""
        out: list[str] = []

        for ch in chunk:
            if self._buffering:
                self._hold += ch

                if ch == "]":
                    m = _TAG_RE.fullmatch(self._hold)
                    if m:
                        tier = int(m.group(1))
                        mood = m.group(2).lower()
                        if self.photo_meta is None:
                            self.photo_meta = _build_meta(tier, mood)
                        logger.info("Stream filter: swallowed photo tag tier=%d mood=%s",
                                    self.photo_meta["tier"], self.photo_meta["mood"])
                    else:
                        out.append(self._hold)
                    self._hold = ""
                    self._buffering = False

                elif ch == "[" and len(self._hold) > 1:
                    out.append(self._hold[:-1])
                    self._hold = "["

                elif len(self._hold) > self._MAX_HOLD:
                    out.append(self._hold)
                    self._hold = ""
                    self._buffering = False
            else:
                if ch == "[":
                    self._buffering = True
                    self._hold = "["
                else:
                    out.append(ch)

        return "".join(out)

    def flush(self) -> str:
        """Call after stream ends. Returns any held-back text."""
        remaining = self._hold
        self._hold = ""
        self._buffering = False
        return remaining
