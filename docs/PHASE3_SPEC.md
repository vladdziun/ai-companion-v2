# Phase 3 — Inline Photo Tag: Implementation Spec

> **Goal:** The LLM learns to emit `[PHOTO: tier=N, mood=X]` tags in its
> replies. The backend parses them out, strips them from user-visible text,
> logs them, and attaches a placeholder image. No real photo library yet —
> just the plumbing.

---

## 1. High-Level Flow

```
User sends message
        │
        ▼
┌─────────────────────────────┐
│  POST /api/chat/:uid/:name  │
│  (chat router)              │
└──────────┬──────────────────┘
           │
           ▼
┌──────────────────────────────────────────────┐
│  llm_service.chat_stream()                   │
│  ─ builds system prompt (now includes        │
│    PHOTO BEHAVIOR section + intimacy_level)   │
│  ─ streams LLM response via Ollama           │
│  ─ splits into bubbles (existing logic)       │
└──────────┬───────────────────────────────────┘
           │
           ▼  full reply assembled
┌──────────────────────────────────────────────┐
│  photo_tag_parser.parse_and_strip()          │
│  ─ regex scans for [PHOTO: tier=N, mood=X]   │
│  ─ extracts list of {tier, mood}             │
│  ─ returns cleaned text (tag removed)        │
│  ─ logs extracted tags                       │
└──────────┬───────────────────────────────────┘
           │
           ▼
┌──────────────────────────────────────────────┐
│  Persist to MongoDB                          │
│  ─ cleaned text (no tag visible)             │
│  ─ photo metadata attached:                  │
│    { url: "/cdn/placeholder.jpg",            │
│      tier, mood, placeholder: true }         │
└──────────┬───────────────────────────────────┘
           │
           ▼
┌──────────────────────────────────────────────┐
│  SSE to frontend                             │
│  ─ text events: cleaned text (no tag)        │
│  ─ final event includes photo_meta if any    │
│  ─ frontend renders placeholder image        │
└──────────────────────────────────────────────┘
```

**From the user's perspective:** they text the companion → she replies with
text → sometimes a placeholder image appears below her message. The
`[PHOTO: ...]` tag is never visible in the UI.

---

## 2. What Changes, File by File

| File | Change | Type |
|---|---|---|
| `backend/app/services/llm_service.py` | Add PHOTO BEHAVIOR section to `build_system_prompt` | LLM/Prompt |
| `backend/app/services/photo_tag_parser.py` | **New file.** Regex parser: extract + strip `[PHOTO: ...]` tags | BE |
| `backend/app/services/llm_service.py` | Modify `chat_stream()` post-stream: parse tags, strip from text, attach placeholder meta | BE |
| `backend/app/database.py` | Extend `save_message()` to accept optional `photo_meta` dict | DB |
| `backend/app/models/schemas.py` | Add `photo_meta` field to `MessageOut` | Schema |
| `backend/app/routers/chat.py` | Pass photo metadata through SSE final event | BE |
| `backend/app/routers/conversations.py` | Include `photo_meta` in `_msg_to_out()` so history loads show photos | BE |
| `backend/app/services/llm_service.py` | Strip tags in `chat_once()` and `generate_opening_message()` fallback paths | BE |
| `frontend/src/components/Chat.js` | Map `photo_meta` in history loading; render placeholder on message + on done event | FE |

No new collections. No new endpoints. No migrations. This phase is purely
additive plumbing on top of the existing chat flow.

---

## 3. Detailed Design

### 3.1 System Prompt Addition — PHOTO BEHAVIOR

A new section is inserted into `build_system_prompt()` **after** the
relationship-tier block (section 4) and **before** anti-repetition
(section 4b). It is gated on `intimacy_level` so the LLM only knows about
moves it's allowed to use at the current level.

```python
def _photo_behavior_prompt(intimacy_level: int) -> str:
    """Teach the LLM when and how to emit [PHOTO: tier=N, mood=X] tags."""

    # Moves available at each intimacy level (cumulative)
    available_moves = []

    if intimacy_level >= 0:
        available_moves.append(
            "1. CASUAL SHARE (free) — a SFW photo of your current moment. "
            "Use naturally every few turns when the vibe is good. "
            "Tag: [PHOTO: tier=0, mood=casual]"
        )

    if intimacy_level >= 1:
        available_moves.append(
            "2. EARNED REWARD (free) — a flirty photo as a 'thank you' when "
            "the user says something sweet, vulnerable, or funny. "
            "Tag: [PHOTO: tier=1, mood=flirty]"
        )

    if intimacy_level >= 2:
        available_moves.append(
            "3. TEASE-UP REDIRECT — when the user pushes for sex too fast, "
            "redirect with character and attach a blurred tease. Don't lecture, "
            "don't shut down, stay clearly interested. "
            f"Tag: [PHOTO: tier={min(intimacy_level + 1, 5)}, mood=flirty]"
        )

    if intimacy_level >= 3:
        available_moves.append(
            "4. SPONTANEOUS SEND — you send a photo unprompted because you're "
            "'in the mood' or thinking about the user. Strong 'I'm into you' signal. "
            "Tag: [PHOTO: tier=3, mood=sexy] or [PHOTO: tier=4, mood=sexy]"
        )

    if intimacy_level >= 4:
        available_moves.append(
            "5. MID-SCENE — during an active explicit scene, send a visual to "
            "intensify the moment. "
            "Tag: [PHOTO: tier=4, mood=explicit] or [PHOTO: tier=5, mood=explicit]"
        )

    moves_text = "\n".join(f"  {m}" for m in available_moves)

    return (
        "PHOTO BEHAVIOR:\n"
        "You can send a photo by including a tag in your reply. Format:\n"
        "  [PHOTO: tier=N, mood=X]\n"
        "where N is 0-5 (intimacy tier) and X is one of: casual, flirty, sleepy, sexy, explicit.\n\n"
        "Place the tag at the END of the text it belongs with, on the same line or the next line. "
        "Only ONE photo tag per reply. The tag will be stripped from visible text automatically.\n\n"
        f"Your current intimacy level is {intimacy_level}. Available photo moves:\n"
        f"{moves_text}\n\n"
        "PHOTO RULES:\n"
        "- Do NOT send photos every message. Most messages are text-only.\n"
        "- At intimacy 0-1, only free casual/flirty photos. No sexual photos.\n"
        "- When the user asks for explicit content too early, use move 3 (tease-up redirect): "
        "stay interested, redirect with character, and include the tag. Examples:\n"
        '  "slow down cowboy. earn it first :) [PHOTO: tier=3, mood=flirty]"\n'
        '  "good things come to those who wait [PHOTO: tier=3, mood=flirty]"\n'
        "- Never mention the tag format to the user. Never say 'PHOTO' or 'tier' out loud.\n"
        "- The photo should match what you're describing — if you say 'this is me right now', "
        "use mood=casual. If you're teasing, use mood=flirty."
    )
```

**Insertion point in `build_system_prompt()`:** after `parts.append(_relationship_guidance(intimacy_level))`
(currently line ~357), add:

```python
    # 4a. Photo behavior — teaches the LLM to emit [PHOTO: ...] tags
    parts.append(_photo_behavior_prompt(intimacy_level))
```

### 3.2 Tag Parser — `photo_tag_parser.py` (new file)

A small, focused module with two public components: `parse_and_strip()`
(batch, for persistence) and `PhotoTagFilter` (streaming, for live SSE).

```python
"""Parse and strip [PHOTO: tier=N, mood=X] tags from LLM output."""
import logging
import re
from typing import Optional

logger = logging.getLogger("ai_companion.photo_tag")

# Matches: [PHOTO: tier=3, mood=flirty]
# Tolerant of whitespace variations the LLM might produce.
_TAG_RE = re.compile(
    r"\[PHOTO:\s*tier\s*=\s*(\d)\s*,\s*mood\s*=\s*(\w+)\s*\]",
    re.IGNORECASE,
)

VALID_MOODS = {"casual", "flirty", "sleepy", "sexy", "explicit"}
PLACEHOLDER_URL = "/cdn/placeholder.jpg"


def parse_and_strip(text: str) -> tuple[str, Optional[dict]]:
    """Strip ALL [PHOTO: ...] tags from text. Use first tag for metadata.

    Returns:
        (cleaned_text, photo_meta_or_None)
    """
    matches = list(_TAG_RE.finditer(text))
    if not matches:
        return text, None

    # Use the first match for photo metadata
    first = matches[0]
    tier = max(0, min(int(first.group(1)), 5))
    mood = first.group(2).lower()
    if mood not in VALID_MOODS:
        logger.warning("Invalid mood '%s' in photo tag, defaulting to 'casual'", mood)
        mood = "casual"

    # Strip ALL tags from text (even if we only use the first)
    cleaned = _TAG_RE.sub("", text).strip()
    # Collapse any double-spaces left behind
    cleaned = re.sub(r"  +", " ", cleaned)

    photo_meta = {
        "tier": tier,
        "mood": mood,
        "url": PLACEHOLDER_URL,
        "placeholder": True,
    }

    logger.info("Parsed photo tag: tier=%d, mood=%s (stripped %d tags total)",
                tier, mood, len(matches))
    return cleaned, photo_meta
```

**Design decisions:**
- Strips **all** tags from text (prevents leaks if LLM emits multiples).
- Uses the **first** tag for metadata (consistent with `PhotoTagFilter`).
- Single canonical implementation — no duplication.

### 3.3 Modify `chat_stream()` — Post-Stream Parsing

Currently, `chat_stream()` in `llm_service.py` does this after streaming:

1. Assembles `full_reply` from `full_buffer`
2. Splits into bubbles via `_SPLIT_PATTERN`
3. Saves each bubble as a separate assistant message

**New behavior** (inserted between steps 1 and 2):

```python
    from app.services.photo_tag_parser import parse_and_strip

    full_reply = "".join(full_buffer).strip()
    if not full_reply:
        return

    # --- Phase 3: parse and strip photo tags ---
    full_reply, photo_meta = parse_and_strip(full_reply)

    if not full_reply:
        return

    # --- existing bubble logic continues with cleaned text ---
    raw_bubbles = [b.strip() for b in _SPLIT_PATTERN.split(full_reply) if b.strip()]
    # ... (rest unchanged)
```

The `photo_meta` is attached to the **last bubble** saved (since the tag
is typically at the end of the reply). This means the photo visually
appears below the final text bubble in the conversation.

```python
    for i, bubble in enumerate(bubbles):
        is_last = (i == len(bubbles) - 1)
        await database.save_message(
            user_id, character_id, "assistant", bubble,
            photo_meta=photo_meta if is_last else None,
        )
```

**Streaming tag stripping:** The `PhotoTagFilter` (§3.3b above) runs
inline during the stream, so the tag **never** reaches the frontend. No
post-hoc correction needed.

**Option B — Inline stream filtering (recommended, implement in Phase 3):**

The tag must **never** reach the user's screen, not even for a flash. We
introduce a `PhotoTagFilter` class that sits between `stream_ollama()` and
the bubble-splitting logic. It intercepts raw LLM chunks, holds back any
text that *could* be the start of a `[PHOTO: ...]` tag, and either
swallows the tag silently or flushes the held text as regular content
once it's proven not to be a tag.

This is the same "hold-back buffer" pattern already used by
`_safe_emit_cut()` for bubble-split delimiters — proven, tested, and
already in the codebase. Applying it to photo tags is a natural extension.

#### How it works

```
stream_ollama() yields raw chunks
        │
        ▼
┌──────────────────────────────┐
│  PhotoTagFilter.feed(chunk)  │
│                              │
│  STATE: normal               │
│  ─ pass chars through        │
│  ─ when '[' seen → BUFFERING │
│                              │
│  STATE: buffering            │
│  ─ accumulate into _hold     │
│  ─ ']' arrived? → check tag  │
│    ✓ matches → swallow,      │
│      record photo_meta       │
│    ✗ no match → flush _hold  │
│      as regular text         │
│  ─ _hold > 50 chars? → not   │
│    a tag, flush as text      │
│  ─ new '[' before ']'? →     │
│    flush old _hold, restart  │
│    buffer from new '['       │
└──────────┬───────────────────┘
           │ filtered chunk (tag-free)
           ▼
   existing bubble_buffer + split logic (unchanged)
```

#### Implementation — `PhotoTagFilter`

Lives in `photo_tag_parser.py` alongside `parse_and_strip`:

```python
class PhotoTagFilter:
    """Streaming filter that intercepts [PHOTO: tier=N, mood=X] tags.

    Usage:
        filt = PhotoTagFilter()
        for chunk in stream:
            clean = filt.feed(chunk)
            # emit `clean` to user (may be "")
        remaining = filt.flush()
        # emit `remaining`
        meta = filt.photo_meta   # dict or None
    """

    _MAX_TAG_LEN = 50   # "[PHOTO: tier=5, mood=explicit]" is 31 chars + whitespace tolerance
    _TAG_RE = re.compile(
        r"\[PHOTO:\s*tier\s*=\s*(\d)\s*,\s*mood\s*=\s*(\w+)\s*\]",
        re.IGNORECASE,
    )

    def __init__(self):
        self._hold: str = ""          # text being held back (potential tag)
        self._buffering: bool = False
        self.photo_meta: Optional[dict] = None  # populated if tag found

    def feed(self, chunk: str) -> str:
        """Process an incoming chunk. Returns text safe to emit to the user.

        May return "" if the chunk is being held back for tag inspection.
        """
        output: list[str] = []

        for char in chunk:
            if self._buffering:
                self._hold += char

                if char == "]":
                    # Bracket closed — is this our tag?
                    m = self._TAG_RE.fullmatch(self._hold)
                    if m:
                        # ✓ Valid photo tag — swallow it entirely
                        tier = max(0, min(int(m.group(1)), 5))
                        mood = m.group(2).lower()
                        if mood not in VALID_MOODS:
                            mood = "casual"
                        if self.photo_meta is None:  # only use FIRST tag
                            self.photo_meta = {
                                "tier": tier,
                                "mood": mood,
                                "url": PLACEHOLDER_URL,
                                "placeholder": True,
                            }
                        logger.info("Stream filter: swallowed photo tag tier=%d mood=%s", tier, mood)
                    else:
                        # ✗ Not our tag — flush held text as regular content
                        output.append(self._hold)
                    self._hold = ""
                    self._buffering = False

                elif char == "[" and len(self._hold) > 1:
                    # New bracket started before old one closed —
                    # the old bracket wasn't a tag. Flush everything
                    # before this new '[', restart buffer from '['
                    output.append(self._hold[:-1])
                    self._hold = "["

                elif len(self._hold) > self._MAX_TAG_LEN:
                    # Buffer too long to be a valid tag — flush all
                    output.append(self._hold)
                    self._hold = ""
                    self._buffering = False

            else:
                if char == "[":
                    # Potential tag start — begin buffering
                    self._buffering = True
                    self._hold = "["
                else:
                    output.append(char)

        return "".join(output)

    def flush(self) -> str:
        """Call once after the stream ends. Returns any text still held back."""
        remaining = self._hold
        self._hold = ""
        self._buffering = False
        return remaining
```

#### Why char-by-char is fine

A typical LLM reply is 50–300 characters. The LLM itself is the
bottleneck by 4+ orders of magnitude (~20 tokens/sec vs. millions of
char ops/sec in Python). The filter adds zero perceptible latency.

#### Integration in `chat_stream()`

The filter wraps the raw stream *before* the bubble logic touches it:

```python
async def chat_stream(user_id, character_id, user_message):
    # ... (context gathering, system prompt, save user message — unchanged) ...

    tag_filter = PhotoTagFilter()       # ← NEW
    full_buffer: list[str] = []
    bubble_buffer = ""
    splits_emitted = 0
    max_splits = _MAX_BUBBLES_PER_REPLY - 1

    async for chunk in stream_ollama(messages, ...):
        full_buffer.append(chunk)       # raw, for logging / debug

        filtered = tag_filter.feed(chunk)   # ← NEW: may return "" if holding back
        if not filtered:
            continue                        # nothing safe to emit yet
        bubble_buffer += filtered           # ← was: bubble_buffer += chunk

        # ... existing bubble split logic (100% unchanged) ...

    # Flush any text the filter was still holding when the stream ended
    tag_remaining = tag_filter.flush()      # ← NEW
    if tag_remaining:
        bubble_buffer += tag_remaining

    # ... existing tail-flush + persistence logic ...

    # Attach photo_meta to the last saved bubble
    photo_meta = tag_filter.photo_meta      # ← NEW
    for i, bubble in enumerate(bubbles):
        is_last = (i == len(bubbles) - 1)
        await database.save_message(
            user_id, character_id, "assistant", bubble,
            photo_meta=photo_meta if is_last else None,
        )

    # Signal photo metadata to the chat router
    if photo_meta:
        yield ("photo", json.dumps(photo_meta))
```

**What changes in the bubble-splitting loop: exactly one line.** Instead
of `bubble_buffer += chunk`, it's `bubble_buffer += filtered`. Everything
else — split detection, `_safe_emit_cut`, cap logic — stays identical.

#### Edge cases the filter handles

| Scenario | What happens |
|---|---|
| `"hey [PHOTO: tier=2, mood=flirty] nice"` | `[` starts buffering → `]` closes → tag match → swallowed. Output: `"hey  nice"` (trailing space cleaned by persistence) |
| `"check [this link]"` | `[` starts buffering → `]` closes → regex doesn't match → flush `[this link]` as text. Output: `"check [this link]"` |
| `"price is [$50]"` | Same — not our tag, flushed as text |
| `"she said [PHOTO: tier=2, mood=fl"` (stream ends mid-tag) | `flush()` returns the partial tag as text. User sees it, but this only happens if the LLM was interrupted. Acceptable degradation. |
| `"[broken [PHOTO: tier=1, mood=casual]"` | First `[` starts buffer → second `[` detected → flush `[broken ` → restart buffer from `[PHOTO...` → `]` closes → tag match → swallowed |
| `"looooong text that starts with [ and goes on for 60+ chars..."` | Buffer exceeds 50 chars → flushed as text. No false swallow. |
| LLM emits tag as very first token | Works — filter starts in normal mode, `[` triggers buffering, tag is swallowed. Empty string emitted. |
| No tag in entire reply | Filter passes everything through with zero effect. `photo_meta` stays `None`. |

#### What this eliminates

- **No `final_text` correction event needed.** The tag never reaches the
  frontend, so there's nothing to "fix" on `done`.
- **No brief flash of `[PHOTO: ...]` in the UI.** Zero visual artifacts.
- **No frontend complexity.** The frontend doesn't need to know about tag
  stripping at all — it just renders whatever text arrives.
- **`parse_and_strip()` is still used** on the `full_reply` before
  persistence as a safety net (belt + suspenders), but the user never
  sees the tag because the stream filter already ate it.

### 3.3c Other LLM Paths — `chat_once()` and `generate_opening_message()`

Both functions use `build_system_prompt()` → the LLM now sees the
PHOTO BEHAVIOR section → it can emit tags. Neither function strips
them. Without a fix, tags leak into the DB and the UI.

**`chat_once()`** — not used by the chat router (which always streams),
but exists as a public function and could be called elsewhere:

```python
async def chat_once(user_id, character_id, user_message) -> str:
    # ... existing code ...
    reply = await call_ollama(messages, ...)

    # --- Phase 3: strip tags before saving ---
    reply, photo_meta = parse_and_strip(reply)

    await database.save_message(
        user_id, character_id, "assistant", reply,
        photo_meta=photo_meta,
    )
    return reply
```

**`generate_opening_message()`** — used by `/start-conversation` when
a character has no authored `opener_messages`:

```python
async def generate_opening_message(user_id, character_id) -> str:
    # ... existing code ...
    reply = await call_ollama(messages, ...)

    # --- Phase 3: strip tags (greeting should never have one, but safety) ---
    reply, _ = parse_and_strip(reply)
    return reply
```

For `generate_opening_message`, we discard the `photo_meta` — no photo
on the greeting. For `chat_once`, we save it.

### 3.4 SSE Protocol Change

Current final event:
```json
{"text": "", "done": true}
```

New final event (when photo tag was parsed):
```json
{
  "text": "",
  "done": true,
  "photo_meta": {"tier": 3, "mood": "flirty", "url": "/cdn/placeholder.jpg", "placeholder": true}
}
```

When no tag: `photo_meta` is absent (backwards compatible — frontend
ignores unknown fields). No `final_text` field is needed because the
stream filter already prevents the tag from ever reaching the frontend.

**Change in `chat.py` `event_stream()`:**

The `chat_stream()` generator yields a new `("photo", payload)` event
after all text/split events are done. The SSE serializer captures it
and includes it in the done event:

```python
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
```

### 3.5 Database — `save_message()` Extension

Add an optional `photo_meta` parameter:

```python
async def save_message(
    user_id: str,
    character_id: str,
    role: str,
    content: str,
    image_base64: Optional[str] = None,
    image_seed: Optional[str] = None,
    photo_meta: Optional[dict] = None,     # ← NEW
) -> dict:
    doc = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "character_id": character_id,
        "role": role,
        "content": content,
        "image_base64": image_base64,
        "image_seed": image_seed,
        "photo_meta": photo_meta,           # ← NEW (None if no photo)
        "created_at": _now(),
    }
    await get_db().messages.insert_one(doc)
    doc.pop("_id", None)
    return doc
```

No new collection. The `photo_meta` dict is embedded directly on the
message document. This is the correct MongoDB pattern — it's always
queried alongside the message, never independently.

### 3.5b History API — `_msg_to_out()` in `conversations.py`

The `_msg_to_out()` helper manually constructs `MessageOut` from the DB
document. It currently omits `photo_meta`, so history loads would never
show photos. Fix:

```python
def _msg_to_out(doc: dict) -> MessageOut:
    return MessageOut(
        id=doc["id"],
        role=doc["role"],
        content=doc["content"],
        created_at=doc["created_at"],
        image_base64=doc.get("image_base64"),
        image_seed=doc.get("image_seed"),
        photo_meta=doc.get("photo_meta"),       # ← NEW
    )
```

Without this, photos only appear during the live stream and vanish on
page reload.

### 3.6 Schema — `MessageOut` Extension

```python
class MessageOut(BaseModel):
    id: str
    role: Role
    content: str
    created_at: datetime
    image_base64: Optional[str] = None
    image_seed: Optional[str] = None
    photo_meta: Optional[dict] = None      # ← NEW
```

Existing messages without `photo_meta` will serialize as `null` —
backwards compatible.

### 3.7 Frontend — Placeholder Image Rendering

Minimal change in `Chat.js`. When a message has `photo_meta`, render a
placeholder image below the text bubble.

**Rendering (applies to both history messages and live stream):**

```jsx
{msg.photo_meta && (
  <div className="photo-placeholder">
    <img
      src="/placeholder-photo.png"
      alt="Photo from companion"
      className="companion-photo"
    />
    <span className="photo-badge">
      {msg.photo_meta.mood} • tier {msg.photo_meta.tier}
    </span>
  </div>
)}
```

**History loading (two places) — must map `photo_meta` from API response:**

```js
// Both the initial load (~line 107) and scroll-back (~line 70) need:
const mapped = msg => ({
  id: msg.id,
  text: msg.content,
  sender: msg.role === 'user' ? 'user' : 'assistant',
  timestamp: new Date(msg.created_at),
  created_at: msg.created_at,
  image: msg.image_base64 || null,
  imageSeed: msg.image_seed || null,
  photo_meta: msg.photo_meta || null,    // ← NEW
});
```

Without this, photos saved to MongoDB would never render on page reload.

**Live stream (`done` event):** if `photo_meta` is present on the
`done` SSE event, attach it to the current (last) bubble. No text
correction needed — the stream filter ensures clean text throughout.

A static placeholder image (`public/placeholder-photo.png`) is added —
a simple branded image or a blurred gradient with a camera icon.

---

## 4. Data Flow — Concrete Example

**Setup:** User at intimacy level 2 with Aria. User sends "send nudes".

```
1. POST /api/chat/user123/aria  { message: "send nudes" }

2. chat.py:
   - validates user & character exist
   - image_service.should_generate_image("send nudes") → False
     (no image-generation keywords match, this is text branch)
   - enters SSE streaming path

3. llm_service.chat_stream():
   - _gather_chat_context() → intimacy_level = 2
   - build_system_prompt() includes:
     • PHOTO BEHAVIOR section with moves 1, 2, 3 available (level 2)
     • Move 3 (tease-up redirect) is highlighted
   - LLM receives system prompt + history + "send nudes"
   - PhotoTagFilter created

4. LLM generates (raw tokens):
   "slow down there. earn it first :) [PHOTO: tier=3, mood=flirty]"

5. Streaming through PhotoTagFilter:
   - tokens "slow down there. earn it first :) " → pass through to user ✓
   - token "[" → filter starts buffering, emits nothing
   - tokens "PHOTO: tier=3, mood=flirty" → held in buffer, user sees nothing
   - token "]" → buffer matches tag regex → SWALLOWED, photo_meta recorded
   - user NEVER sees any part of the tag

6. Stream ends. tag_filter.flush() returns "" (nothing held).
   tag_filter.photo_meta = { tier: 3, mood: "flirty", ... }

7. parse_and_strip() runs on full_reply as safety net (belt + suspenders):
   cleaned: "slow down there. earn it first :)"

8. Bubble persistence:
   save_message(user_id, char_id, "assistant",
     "slow down there. earn it first :)",
     photo_meta={ tier: 3, mood: "flirty", url: "/cdn/placeholder.jpg", placeholder: true }
   )

9. Final SSE event:
   { "done": true, "photo_meta": {"tier": 3, "mood": "flirty", ...} }

10. Frontend:
    - Appends placeholder image below the last bubble
    - User sees: clean text + placeholder photo
    - Tag was never visible at any point during streaming
```

---

## 5. Edge Cases

| Case | Handling |
|---|---|
| LLM emits no tag | `parse_and_strip` returns `(text, None)`. No photo. Existing flow unchanged. |
| LLM emits 2+ tags | All tags stripped. Only first used for `photo_meta`. |
| LLM emits malformed tag (e.g. `[PHOTO: tier=x]`) | Regex doesn't match → tag stays in text. Acceptable for Phase 3; can add fuzzy matching later. |
| LLM emits tag with invalid mood | Parser defaults to `"casual"`. Logged as warning. |
| LLM emits tag with tier > 5 | Clamped to 5. |
| LLM emits tag at intimacy 0 with tier=4 | **Tag is still parsed and placeholder attached.** Enforcement of tier-vs-intimacy is a prompt-level concern in Phase 3. Hard backend enforcement deferred to Phase 4 when real photos exist. |
| Tag appears mid-sentence | Parser strips it; surrounding text is joined. E.g. `"look at this [PHOTO: tier=0, mood=casual] pretty sunset"` → `"look at this pretty sunset"`. |
| Image branch triggered (NSFW keywords) | Image branch in `chat.py` fires first, skips streaming entirely. Photo tags are irrelevant here — the image service handles visuals. No conflict. |
| Multi-bubble reply with tag in first bubble | Tag is stripped from the full reply before bubble splitting. `photo_meta` attaches to the last saved bubble (visual consistency — photo at bottom). |
| LLM emits 2 tags in one reply (stream) | `PhotoTagFilter` swallows both but only records the **first** (guarded by `if self.photo_meta is None`). Consistent with `parse_and_strip()` which also uses the first match. |
| Tag emitted in `generate_opening_message()` | `parse_and_strip()` strips it; `photo_meta` is discarded (no photo on greetings). |
| Tag emitted in `chat_once()` (non-streaming path) | `parse_and_strip()` strips it; `photo_meta` is saved to the message. |
| History reload after a photo message was saved | `_msg_to_out()` includes `photo_meta` → API returns it → frontend maps it → placeholder renders. Photo survives page reload. |
| Trailing space before swallowed tag in stream | `"hey :) [TAG]"` → filter outputs `"hey :) "` (trailing space). Cosmetic only; `parse_and_strip` cleans this for persistence via `.strip()`. |

---

## 6. What This Phase Does NOT Do

- **No real photos.** Placeholder only. Real photo picker comes in Phase 4.
- **No blur/unlock logic.** All placeholders are shown as-is. Paywall comes in Phase 5.
- **No backend tier enforcement.** The prompt tells the LLM which moves are available; if the LLM ignores it, the tag is still processed. Hard gating deferred to Phase 4.
- **No photo collection/schema.** No `photos` or `shown_photos` MongoDB collections.
- **No credits.** No user balance, no purchases.
- **No frontend polish.** The placeholder is a static image with debug info (tier/mood badge). Pretty rendering comes in Phase 4.

---

## 7. Files to Create / Modify

### New Files
| File | Purpose |
|---|---|
| `backend/app/services/photo_tag_parser.py` | Tag regex parser + stripper |
| `frontend/public/placeholder-photo.png` | Static placeholder image |

### Modified Files
| File | Lines affected | Change summary |
|---|---|---|
| `backend/app/services/llm_service.py` | `build_system_prompt()` (~L357) | Add `_photo_behavior_prompt()` function, insert call after relationship guidance |
| `backend/app/services/llm_service.py` | `chat_stream()` (~L590-610) | Import `PhotoTagFilter`, wrap stream chunks through filter, yield photo event, attach photo_meta to last saved bubble |
| `backend/app/services/llm_service.py` | `chat_once()` (~L480) | Strip tags via `parse_and_strip()` before saving |
| `backend/app/services/llm_service.py` | `generate_opening_message()` (~L612) | Strip tags from generated greeting (discard photo_meta) |
| `backend/app/database.py` | `save_message()` (~L132) | Add `photo_meta` param, include in doc |
| `backend/app/models/schemas.py` | `MessageOut` (~L65) | Add `photo_meta: Optional[dict]` field |
| `backend/app/routers/chat.py` | `event_stream()` (~L85-100) | Handle `photo` event type, include `photo_meta` in done event |
| `backend/app/routers/conversations.py` | `_msg_to_out()` (~L33) | Pass `photo_meta` from DB doc to `MessageOut` |
| `frontend/src/components/Chat.js` | History mapping (~L70, ~L107) | Add `photo_meta: msg.photo_meta \|\| null` to both history load paths |
| `frontend/src/components/Chat.js` | SSE handler + message render | Render placeholder when `photo_meta` present on done event |

---

## 8. Testing Strategy

### Unit Tests

**`test_photo_tag_parser.py`** (new):

#### `parse_and_strip` tests (persistence safety net):
```python
def test_basic_tag_extraction():
    text = "look at me :) [PHOTO: tier=0, mood=casual]"
    cleaned, meta = parse_and_strip(text)
    assert cleaned == "look at me :)"
    assert meta["tier"] == 0
    assert meta["mood"] == "casual"

def test_no_tag():
    cleaned, meta = parse_and_strip("just regular text")
    assert cleaned == "just regular text"
    assert meta is None

def test_multiple_tags_strips_all_uses_first():
    text = "first [PHOTO: tier=1, mood=flirty] second [PHOTO: tier=3, mood=sexy]"
    cleaned, meta = parse_and_strip(text)
    assert "[PHOTO" not in cleaned
    assert meta["tier"] == 1
    assert meta["mood"] == "flirty"

def test_invalid_mood_defaults():
    text = "hey [PHOTO: tier=2, mood=banana]"
    cleaned, meta = parse_and_strip(text)
    assert meta["mood"] == "casual"

def test_tier_clamped():
    text = "hey [PHOTO: tier=9, mood=sexy]"
    _, meta = parse_and_strip(text)
    assert meta["tier"] == 5

def test_tag_mid_sentence():
    text = "look at this [PHOTO: tier=0, mood=casual] sunset"
    cleaned, _ = parse_and_strip(text)
    assert cleaned == "look at this sunset"

def test_case_insensitive():
    text = "hey [photo: Tier=2, Mood=Flirty]"
    _, meta = parse_and_strip(text)
    assert meta["tier"] == 2
    assert meta["mood"] == "flirty"
```

#### `PhotoTagFilter` tests (streaming — the critical path):
```python
def test_filter_swallows_tag():
    f = PhotoTagFilter()
    out = f.feed("hey :) [PHOTO: tier=2, mood=flirty]")
    out += f.flush()
    assert "[PHOTO" not in out
    assert "hey :)" in out
    assert f.photo_meta["tier"] == 2
    assert f.photo_meta["mood"] == "flirty"

def test_filter_passes_normal_brackets():
    f = PhotoTagFilter()
    out = f.feed("the price is [$50] ok")
    out += f.flush()
    assert out == "the price is [$50] ok"
    assert f.photo_meta is None

def test_filter_char_by_char_streaming():
    """Simulate token-by-token arrival like a real LLM stream."""
    f = PhotoTagFilter()
    text = "hey [PHOTO: tier=1, mood=casual] bye"
    collected = []
    for char in text:
        collected.append(f.feed(char))
    collected.append(f.flush())
    result = "".join(collected)
    assert "[PHOTO" not in result
    assert "hey" in result
    assert "bye" in result
    assert f.photo_meta["tier"] == 1

def test_filter_realistic_chunks():
    """Simulate multi-token chunks like Ollama actually sends."""
    f = PhotoTagFilter()
    chunks = ["slow down ", "cowboy. ", "earn it ", ":) [PHO", "TO: tier=", "3, mood=fl", "irty]"]
    collected = []
    for chunk in chunks:
        collected.append(f.feed(chunk))
    collected.append(f.flush())
    result = "".join(collected)
    assert result.strip() == "slow down cowboy. earn it :)"
    assert f.photo_meta["tier"] == 3

def test_filter_no_tag():
    f = PhotoTagFilter()
    out = f.feed("just normal text nothing special")
    out += f.flush()
    assert out == "just normal text nothing special"
    assert f.photo_meta is None

def test_filter_long_bracket_not_swallowed():
    """Brackets longer than MAX_TAG_LEN are flushed, not held forever."""
    f = PhotoTagFilter()
    long_bracket = "[" + "x" * 60 + "]"
    out = f.feed(long_bracket)
    out += f.flush()
    assert long_bracket in out
    assert f.photo_meta is None

def test_filter_nested_brackets():
    """New [ before ] closes flushes the old buffer."""
    f = PhotoTagFilter()
    out = f.feed("[broken [PHOTO: tier=1, mood=casual]")
    out += f.flush()
    assert "[broken " in out
    assert "[PHOTO" not in out
    assert f.photo_meta["tier"] == 1

def test_filter_stream_ends_mid_tag():
    """If stream ends mid-tag, flush returns the partial text."""
    f = PhotoTagFilter()
    out = f.feed("hey [PHOTO: tier=2, mood=fli")
    out += f.flush()
    assert "[PHOTO: tier=2, mood=fli" in out
    assert f.photo_meta is None
```

### Integration Test (manual or automated)

1. Set a character to intimacy level 2+
2. Send a sexually aggressive message
3. Verify in logs: `Parsed photo tag: tier=X, mood=Y`
4. Verify in MongoDB: message doc has `photo_meta` field, `content` has no `[PHOTO: ...]`
5. Verify in SSE output: `done` event contains `photo_meta`
6. Verify that during streaming, the `[PHOTO: ...]` tag was NEVER emitted to the user
6. Verify in UI: placeholder image appears, no tag text visible

### What to Watch For

- The LLM may not reliably emit tags with the 8B local model. Test with
  70B (RunPod) for best results. If the 8B model struggles, consider
  adding few-shot examples to the prompt.
- Tags may appear in unexpected positions (mid-word, inside quotes).
  The regex handles this, but log unusual patterns for prompt tuning.

---

## 9. Acceptance Criteria

- [ ] Chat with a character at intimacy 2+, push with sexual message
- [ ] **During streaming**, the `[PHOTO: ...]` tag is never visible in the UI — not even for a flash
- [ ] LLM reply arrives with clean text only
- [ ] Backend logs show: `Stream filter: swallowed photo tag tier=N mood=X`
- [ ] MongoDB message document has `photo_meta` field with tier, mood, url, placeholder
- [ ] MongoDB message `content` field contains only the cleaned text
- [ ] Placeholder image appears in the chat UI attached to the message
- [ ] **Reload the page** — placeholder image still appears on the message (history load path works)
- [ ] Chat with a character at intimacy 0 — casual photo tags may appear but are rare; no sexual photo tags
- [ ] Regular `[bracket text]` in LLM replies passes through unmodified (no false swallows)
- [ ] If LLM emits 2 tags, both are stripped, only the first is used for `photo_meta`
- [ ] Messages without photo tags work exactly as before (no regression)
- [ ] Multi-bubble replies with a tag: tag stripped cleanly, photo attaches to last bubble
- [ ] `generate_opening_message()` fallback: if LLM emits a tag, it's stripped and no photo is attached
- [ ] All existing tests pass (no breaking changes to message format)
