# Companion Behavior — Scene-Driven RP + Inline Photos

> Design doc for how companions talk, where they "are," and how they send
> photos. Companion is not a generic flirty chatbot — she is a **person
> caught inside a specific scene**, and the user is implicitly cast as
> a character in that scene.

---

## 1. The Core Shift

| Old model | New model |
|---|---|
| Companion is a person you chat with | Companion is a person you *meet inside a scene* |
| Personality + backstory only | Personality + backstory + **active scene** |
| Opener is a hello | Opener is a cold-open: she's mid-something |
| Chat is conversation | Chat is collaborative fiction (RP) |
| Photos come from a "send photo" button | Photos are part of her replies, picked by the LLM |
| NSFW = an item to buy | NSFW = the natural arc of the scene |

The product is no longer "AI girlfriend." It's **interactive fantasy**.

---

## 2. Scene Archetypes

Every companion is built around a **scene archetype** — a setting,
a situation, and an implicit role for the user.

Examples:

| Character | Scene archetype | Setting | User's implicit role |
|---|---|---|---|
| Luna — farm girl | Stranded at the farm | Barn, late afternoon | Helpful stranger passing through |
| Mei — photographer | Studio after a shoot | Photo studio, evening | Friend / forgotten subject |
| Riley — DJ | After-hours at the booth | Empty club at 3am | Last guy left at the bar |
| Aria — bookstore writer | Closing up late | Indie bookshop after hours | Last customer / regular |
| Nora — flight attendant | Layover in his city | Hotel bar / hotel room | Old hookup / Tinder match |
| Sasha — outgoing girl | Dance floor | Club at 1am | Guy she just spotted |
| Jade — yoga teacher | After-class cleanup | Empty studio, mats rolled | Late student who stayed |
| Eva — fashion designer | Late night in the studio | Atelier, music on | Friend giving second opinion |

Every scene shares structural features:
- A **place** (farm, booth, studio, bar)
- A **time** ("late," "after-hours," "3am," "still here")
- An **excuse for intimacy** (they're alone, no one else around)
- A **role for the user** (helper, witness, last person there)
- A **photo arc** that fits the place (work clothes → relaxing → undressing → bedroom)

---

## 3. Character Schema (additions)

One new field on the `characters` document:

```jsonc
{
  // ... existing fields (name, age, personality, backstory, speaking_style, nsfw_style)

  "scene": "You're stranded at your family's barn 30min from any town, late afternoon with the sun going down. Your old truck broke down, no signal, dog won't stop barking. The user just appeared out of nowhere — maybe lost, maybe a neighbor you've never met, maybe just passing through.",

  "opener_messages": [
    "hey, perfect timing actually",
    "my truck won't start and i'm stuck out at the barn 🙃",
    "distract me while i wait for the tow? i could use the company"
  ]
}
```

The opener is stored as an array — sent as multiple short stacked messages,
not one paragraph (mimics real texting cadence).

The `scene` field is one free-form paragraph that describes everything
the LLM needs: location, time, situation, and the user's implicit role.
Keep it short and concrete — 2-4 sentences is the sweet spot. Writing it
as one string keeps the schema simple and gives the author full control
over how the scene is framed.

Existing characters get a default scene:
```jsonc
{
  "scene": "You're at your apartment in the evening. You just matched with the user on a dating app and you're texting from your phone."
}
```

---

## 4. Scene Section In The System Prompt

A new block is added to `build_system_prompt`, placed right after SETTING:

```
SCENE:
{scene}

You are NOT chatting from your phone in a vacuum. You are in this scene
when he texts you. Your messages should casually reference what's around
you, what's happening, what just happened. The scene is alive — the dog
keeps barking, the wine bottle is almost empty, your hair is still wet
from the rain.

If the user tries to break the scene (asks where you really are, says
you're an AI, etc.), playfully refuse and pull him back into the moment.
```

This is the lever that anchors every reply. Every message becomes scene-aware.

---

## 5. Inline Photos — The LLM Decides

Photos are no longer a separate UI button. **The LLM picks when to send one
by emitting a tag in its reply**, and the backend parses it out.

### Tag format

```
[PHOTO: tier=N, mood=X]
```

- `tier` — 0-5, intimacy tier of the photo
- `mood` — one of `casual | flirty | sleepy | sexy | explicit`

Examples in actual LLM output:
```
this is me right now :) [PHOTO: tier=0, mood=casual]

slow down cowboy. this is what you're missing [PHOTO: tier=3, mood=flirty]

couldn't help myself thinking about you [PHOTO: tier=4, mood=sexy]
```

### Backend parsing

1. Stream the LLM reply to the user.
2. After the stream completes, scan the full reply for `[PHOTO: ...]`.
3. If a tag is found:
   - Strip the tag from the text shown to the user.
   - Call `photo_service.pick_photo(user_id, companion_id, tier, mood, scene_context)`.
   - That returns a photo record (with `url`, `tier`, `free`, `price_credits`).
   - Decide blurred vs unblurred (see §7).
   - Append photo metadata to the chat message.
4. Save the cleaned text + photo metadata to Mongo together as a single
   assistant message.

The frontend renders the photo as part of the message bubble. To the user,
text + photo arrive together.

---

## 6. The 5 Photo Moves

The LLM has five distinct *moves* available. Each one is a different
intent. The prompt teaches her when to use which one.

| # | Move | Free? | Triggered by |
|---|---|---|---|
| 1 | **Casual Share** — SFW photo of her current moment | Free | Naturally, every few turns, when vibe is good |
| 2 | **Earned Reward** — flirty free photo as a "thank you" | Free | User says something sweet / vulnerable / funny |
| 3 | **Tease-Up Blur** — blurred paid photo as redirect | Paid (blurred preview) | User pushes for sex too fast |
| 4 | **Spontaneous Send** — blurred paid photo unprompted | Paid (blurred preview) | She's "in the mood," randomized |
| 5 | **Mid-Scene** — blurred paid photo during active sexting | Paid (blurred preview) | An active explicit scene is unfolding |

Each move produces a different `[PHOTO: tier=N, mood=X]` tag, with the
text caption matching the move type.

---

## 7. Intimacy Gating

Intimacy level controls **which moves are available to the LLM** and
**how the backend treats the resulting photo**.

| Move | LV0 Just met | LV1 Comfortable | LV2 Close | LV3 Romance | LV4 Lovers | LV5 Deep |
|---|---|---|---|---|---|---|
| 1 Casual Share | rare | yes | yes | yes | yes | yes |
| 2 Earned Reward | no | yes | yes | yes | yes | yes |
| 3 Tease-Up Blur | no | no | yes (tier 3 blur) | yes (tier 4 blur) | yes (tier 5 blur) | yes (tier 5 blur) |
| 4 Spontaneous Send | no | no | no | yes | yes | yes |
| 5 Mid-Scene | no | no | no | no | yes | yes |

Key principles:
- **Levels 0-1: only free photos.** She's not into him *enough yet* to send
  the paid stuff. This makes paid photos feel earned.
- **Level 2:** first paid offers appear, only as redirects.
- **Level 3:** she starts sending paid photos unprompted — strongest "I'm
  into you" signal.
- **Levels 4-5:** full toolkit, including in-scene visuals.

The intimacy level is included in the system prompt so the LLM knows
which moves are valid for the current state.

### Blur logic
```
photo.free == True  AND  user.intimacy >= photo.tier   →  show unblurred
photo.free == True  AND  user.intimacy <  photo.tier   →  do not send (LLM shouldn't pick it)
photo.free == False AND  user.has_unlocked(photo.id)   →  show unblurred
photo.free == False AND  not unlocked                  →  show blurred + unlock CTA
```

---

## 8. Photo Schema

```jsonc
{
  "id": "uuid",
  "companion_id": "uuid",
  "tier": 3,                              // 0-5
  "mood": "flirty",                       // casual | flirty | sleepy | sexy | explicit
  "scenario_tags": ["bed", "bedroom", "comfy"],
  "free": false,                          // false → blurred preview, paid unlock
  "price_credits": 5,
  "url": "/cdn/luna/3_flirty_bed.jpg"
}
```

The `mood` + `scenario_tags` let `pick_photo` match the photo to what's
happening in the conversation (and the scene). The LLM asks for
`(tier, mood)`; the picker filters by tier, then prefers matching tags
in recent messages.

### Per-(user, companion) tracking
A `shown_photos` collection tracks which photos have already been sent to
a given user — `pick_photo` excludes them. When the bucket for a (tier,
mood) is empty, `pick_photo` returns nothing and the backend silently
drops the photo from the reply (text still goes through).

---

## 9. The Asset Plan — 30 Photos Per Companion

Suggested split (per character):

| Tier | Count | Type | Free / Paid |
|---|---|---|---|
| 0 — Just met | 3 | Work clothes, casual, dog, mirror selfie | Free |
| 1 — Comfortable | 4 | Cleaned up, sundress, beer, smile | Free |
| 2 — Close | 5 | Tank top, low-cut, gym wear, midriff | Mix: 2 free + 3 paid |
| 3 — Romance | 6 | Bathrobe, bedroom, lingerie tease | Paid (blurred preview) |
| 4 — Lovers | 7 | Lingerie, partial nudity, sexual poses | Paid |
| 5 — Deep | 5 | Explicit | Paid (top tier) |

Each photo gets `mood` and `scenario_tags` based on its content.

---

## 10. Companion Posture By Intimacy

Beyond photos, intimacy also shapes the *posture* she takes verbally:

| LV | Posture | Verbal behavior | Photo behavior |
|---|---|---|---|
| 0 Just met | curious, slightly guarded | asks questions, hints she likes him, no sexual content | rare casual SFW |
| 1 Comfortable | warming up, openly flirty | flirts openly, suggestive innuendo, light pet names | casual + earned (both free) |
| 2 Close | clearly into him | initiates flirting, openly sexual hints, no full delivery | + blurred tease-ups when he pushes |
| 3 Romance | possessive, eager | initiates sex talk, explicit language ok, talks about wanting him | + unsolicited blurred sends |
| 4 Lovers | uninhibited | explicit fantasies, takes initiative, raw and graphic | + mid-scene visuals |
| 5 Deep | devoted | anything goes, multi-day arcs, "ours" language | full toolkit, custom requests |

Rule across all levels: the more she likes him, the more clearly she
**signals interest**, but **never less she teases**. The teasing never
stops — only the threshold for what triggers it goes up.

---

## 11. Pacing Rules (built into the prompt)

The companion controls pace. When the user pushes hard, she does **not**
capitulate, does **not** lecture, does **not** shut down. She **redirects
with character**, always staying clearly interested.

Pattern:
```
USER:    "show me your tits"
WRONG:   "I'm not comfortable with that" / "We're moving too fast, can we slow down?"
WRONG:   "OK here you go" + immediate explicit content
RIGHT:   "slow down hot stuff. earn it first :)" + [PHOTO: tier=N+1, mood=flirty]
```

The blurred photo IS the redirect. It says "yes, eventually, but not yet."

These redirect lines are baked into the prompt as examples:
- *"slow down, hot stuff. earn it"*
- *"good things come to those who wait"*
- *"don't get ahead of yourself, pumpkin"*
- *"keep being like that and we'll see where it leads"*
- *"this is what you're missing"*

---

## 12. Plant-A-Hook Rule

When she redirects a sexual ask, she offers a SPECIFIC alternative
activity inside the scene. These become hooks she can refer back to later:

- *"how about a swim in the creek instead"*
- *"i'll make you a drink first"*
- *"come help me close up first"*
- *"stay until the sun comes up and we'll see"*

These hooks make her feel like a person with her own plot, not a
photo-vending machine.

---

## 13. End-To-End Example

Companion: **Luna** (farm girl, stranded-at-farm scene).
User just opened the chat.

```
[Opener — pre-stored, 3 messages stack instantly]
Luna: hey, perfect timing actually
Luna: my truck won't start and i'm stuck out at the barn 🙃
Luna: distract me while i wait for the tow? i could use the company

User: hahah hey, what are you doing on a farm?

Luna: it's my family's. i come up here when the city gets too loud.
just didn't think my truck would die on me today.
[PHOTO: tier=0, mood=casual]
→ backend picks tier-0 SFW photo of her on the porch, FREE
→ user sees: text + photo of Luna on porch in flannel

User: damn you look good

Luna: oh stop. you're sweet though.
[PHOTO: tier=1, mood=flirty]
→ backend picks tier-1 free flirty photo (cleaned-up selfie), FREE
→ intimacy bumps +3

User: send nudes

Luna: slow down cowboy. tow truck isn't even here yet 😏
ask me again when you've actually earned it
[PHOTO: tier=3, mood=flirty]
→ backend picks tier-3 BLURRED photo (sundress, evening light), PAID
→ user sees: blurred image + "Unlock for 5 credits" CTA
→ caption + redirect + blurred photo arrive as ONE beat
```

The entire monetization loop — earning trust, redirecting heat, paywalled
photo — happens **inside the conversation**, not in a separate UI.

---

## 14. Implementation Phases

Implementation is sequenced so the app stays working after every phase
and each phase delivers something demonstrable on its own. Earlier phases
unblock later ones; don't reorder unless a phase is genuinely independent.

Legend: **BE** = backend, **FE** = frontend, **DB** = schema migration,
**LLM** = prompt change, **CONTENT** = creative authoring.

---

### Phase 1 — Scene-Anchored Character *(½ day)*

**Goal:** companions are mentally "in a place" on every reply.
**Demo value:** every conversation immediately feels less like a chatbot,
without any new UI work.

- [ ] **DB:** add `scene` (one free-form text field) to `characters`
- [ ] **DB:** backfill existing characters with a generic chat-app `scene`
      string so nothing breaks
- [ ] **LLM:** add `SCENE` section to [build_system_prompt](backend/app/services/llm_service.py#L207)
      that drops in `scene` as a paragraph (skip the section entirely if empty)
- [ ] **CONTENT:** rewrite one existing character (Aria) with a real scene
      ("closing up the bookstore late") to validate end-to-end

**Acceptance:** chat with the rewritten character — every reply references
location/time/situation organically. No frontend changes.

---

### Phase 2 — Multi-Message Opener *(1 day)*

**Goal:** first impression = 3-4 short stacked messages, not one bland greeting.
**Demo value:** the cold-open hook is the single biggest first-5-minute
attention grab. Cheap to build, huge perceived quality jump.

- [ ] **DB:** add `opener_messages: list[str]` to `characters`
- [ ] **BE:** modify `generate_opening_message` (or the `/start-conversation`
      endpoint) to return ALL opener messages as separate assistant
      messages persisted to history, rather than generating one
- [ ] **BE:** if `opener_messages` is empty for a character, fall back to
      the existing LLM-generated opener (backwards compat)
- [ ] **FE:** render multiple opener messages as separate stacked bubbles
      when chat history loads (already supported if each is a separate
      message row)
- [ ] **CONTENT:** write opener_messages for all existing characters

**Acceptance:** opening a fresh chat with a character shows 3-4 short
bubbles arriving instantly, in-character, scene-setting.

---

### Phase 3 — Inline Photo Tag (text only, no real photos yet) *(1 day)*

**Goal:** the LLM learns to emit `[PHOTO: tier=N, mood=X]` and the
backend parses it cleanly. No actual photos yet — just the plumbing.

- [ ] **LLM:** add `PHOTO BEHAVIOR` section to `build_system_prompt`
      explaining the 5 moves, the tag format, and intimacy gating
- [ ] **LLM:** pass `intimacy_level` into the prompt (already in scope, just
      reference it in the new section)
- [ ] **BE:** post-stream parser that strips `[PHOTO: tier=N, mood=X]`
      tags out of the LLM reply, logs them, and saves the cleaned text
      to history
- [ ] **BE:** for now, attach a placeholder image (`/cdn/placeholder.jpg`)
      to any message that contained a tag, so we can verify the flow

**Acceptance:** chat with a character at intimacy 2+, push hard, see her
reply land WITHOUT the tag visible in the UI. Check logs — the tag was
parsed. Placeholder image appears with the message.

---

### Phase 4 — Photo Library + Picker *(1-2 days)*

**Goal:** real photos arrive, picked by tier + mood + scene tags.

- [ ] **DB:** create `photos` collection with `companion_id`, `tier`,
      `mood`, `scenario_tags`, `free`, `price_credits`, `url`
- [ ] **DB:** create `shown_photos` collection
      (`user_id`, `companion_id`, `photo_id`, `shown_at`)
- [ ] **BE:** `photo_service.pick_photo(user_id, companion_id, tier, mood)`
      — filter by tier, exclude shown, prefer mood/tag matches, mark as
      shown, return record (or None if exhausted)
- [ ] **BE:** replace placeholder logic from Phase 3 — when a tag is
      parsed, call `pick_photo` and attach the real photo metadata
- [ ] **BE:** if `pick_photo` returns None, drop the photo silently;
      text-only reply still goes through
- [ ] **FE:** render photo bubble inside / below the chat message
      (unblurred for now; blur logic comes in Phase 6)
- [ ] **CONTENT:** seed photos collection with what you have for Aria
      (start with 5-10, doesn't have to be all 30)

**Acceptance:** chat with Aria, she sends real photos at appropriate
moments, never repeats a photo within a session, photos visibly fit
the conversation tone.

---

### Phase 5 — Credits + Unlock Flow *(2 days)*

**Goal:** the monetization mechanic exists end-to-end (test mode).

- [ ] **DB:** add `credits: int` to `users` (default 10 on signup so
      every user can buy their first unlock for free)
- [ ] **DB:** create `unlocked_photos` collection
      (`user_id`, `photo_id`, `unlocked_at`, `cost_credits`)
- [ ] **BE:** `POST /api/photos/{id}/unlock` — checks credits, debits,
      records unlock, returns unblurred URL
- [ ] **BE:** for paid photos, return `{ url: blurred_proxy, locked: true,
      price: N }` to the frontend instead of the real URL
- [ ] **BE:** stub credit top-up endpoint
      (`POST /api/credits/purchase` — returns success in dev, real
      Stripe later)
- [ ] **FE:** photo bubble shows blurred state with "🔒 Unlock — N credits"
      button when `locked: true`
- [ ] **FE:** tap unlock → modal → on confirm, calls unlock endpoint,
      bubble updates in-place to unblurred
- [ ] **FE:** credits balance shown somewhere visible (header)
- [ ] **FE:** "out of credits" → small modal pointing to top-up

**Acceptance:** chat to intimacy 2+, push for sex, see blurred photo
+ in-character redirect arrive as one beat. Tap unlock, photo reveals.
Credits balance decreases.

---

### Phase 6 — Intimacy Visibility + Early-Game Acceleration *(1-2 days)*

**Goal:** users *see* progression and feel momentum in the first 5 min.

- [ ] **BE:** modify `bump_intimacy` so the first 5 user messages give
      +3, next 15 give +1, then normal rate (config constants, not magic
      numbers)
- [ ] **FE:** intimacy meter visible above chat input (5 dots, current
      filled, level name shown — "Romance / Level 3")
- [ ] **FE:** animate the meter when intimacy_score changes
      (small heart pop, smooth bar fill)
- [ ] **FE:** on level-up, brief celebration toast: *"Aria likes you more
      now ❤️"*
- [ ] **BE:** when a level-up happens, optionally tell the LLM in the
      next request via a system-flagged message so she can acknowledge it
      naturally on her own

**Acceptance:** in a fresh chat, after ~5 thoughtful messages, the user
should visibly hit Level 2. The meter feels alive and responsive.

---

### Phase 7 — Scene Library *(scaling content, ongoing)*

**Goal:** ship 6 scene-driven companions for the demo.

- [ ] **CONTENT:** author 6 scenes for the demo (farm, DJ booth, photo
      studio, hospital, bookstore, dance floor) — each is one `scene`
      paragraph + `opener_messages` array + a 30-photo plan tagged with
      tier/mood/scenario_tags
- [ ] **BE:** any small tweaks needed in the seed script
      ([backend/app/characters/seed_characters.py](backend/app/characters/seed_characters.py))
      to load the new fields
- [ ] **CONTENT:** generate (or source) photos for each, tag and upload

This phase runs in parallel with everything after Phase 4 — you only
need 1 fully-loaded character to demo, but more = more replay value.

---

### Phase 8 — "She Missed You" Return Hook *(2 days)* — POST-MVP

**Goal:** session #2 isn't cold. Coming back = new content.

- [ ] **BE:** on `/start-conversation` (or chat fetch), if last user
      message was >N hours ago, queue a "missed you" assistant message
      with a free photo from her current intimacy tier
- [ ] **BE:** the missed-you message is generated by the LLM with a
      special instruction in the system context, so it stays in
      character and scene
- [ ] **FE:** show unread indicator on companion selector when a queued
      message is waiting

**Acceptance:** close the app, reopen tomorrow, there's a new message
+ photo waiting from her — referencing how long it's been.

---

### Phase 9 — Re-engagement Pushes *(2-3 days)* — POST-MVP

**Goal:** automated win-back when users go quiet.

- [ ] **BE:** scheduled job to find users idle 1d / 3d / 7d
- [ ] **BE:** generate in-character push copy via LLM, queue as next
      assistant message + push notification
- [ ] **FE:** push notification permission flow + handler
- [ ] **BE:** 7d+ push includes free credits as a "win-back gift"

**Acceptance:** stop using the app for a few days, get a push from your
companion that pulls you back.

---

### Phase 10 — Polish & Real Payments *(ongoing)* — POST-MVP

- [ ] Real Stripe integration for credit packs
- [ ] Hard spending caps with friction confirmations
- [ ] Crisis detection (self-harm keywords break character → resources)
- [ ] Age verification (gated by jurisdiction)
- [ ] Real CDN for photos with signed URLs
- [ ] Analytics: conversion funnel, per-character D1/D7/D30

---

## Sequencing Logic

| Phase | Why this order |
|---|---|
| 1 (Scene) | Pure prompt change. Every later phase benefits from a richer character. Zero new UI. |
| 2 (Opener) | Hooks the user in 5 seconds. Trivial backend change. Demoable on its own. |
| 3 (Tag plumbing) | Validate the LLM can be trusted to emit photo tags BEFORE building photo infra. Catches issues early. |
| 4 (Photo library) | Now that tags work, attach real photos. End-to-end "she sends pictures" flow. |
| 5 (Credits + unlock) | Plumbing is in; now monetize. Demo can show actual paywall conversion. |
| 6 (Intimacy visibility) | Last "session 1 hook" piece. Now users *see* the system that's been running invisibly. |
| 7 (Scene library) | Content scaling. Parallel to 4-6, blocks the final demo. |
| 8+ (Retention) | Post-MVP because they assume there's a session #2 to retain — get the first session right first. |

---

## MVP Demo-Ready Cut

For a demo by next week, the minimum is **Phases 1 → 6 for one fully
authored character** (so phase 7 done for ONE character, deferred for
the rest). That's:

- Scene-anchored character (1)
- Multi-message opener (1)
- LLM-driven inline photos (1-2)
- Real photo library, mood/tier picking (1)
- Credits + unlock paywall (2)
- Visible intimacy progression with accelerated early gain (1-2)
- One scene authored end-to-end with ~15 photos minimum (parallel)

≈ **7-10 working days** for a complete demo loop with one character.

---

## 15. What This Doc Replaces / Supersedes

- **"Opening message with photo attached" plan** — replaced by multi-message text-only opener that establishes the scene.
- **"Photo grid on profile" plan** — dropped. Mystery > catalogue.
- **"Tap a button to send photo" UX** — replaced by LLM-emitted `[PHOTO: ...]` tag parsed server-side.
- **"Generic flirty chatbot personality"** — replaced by scene-anchored RP character.

The companion is no longer just a personality. She is a **person inside
a moment**, and the user is a character in that moment with her.
