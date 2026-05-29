# AI Companion (v2)

Web app for chatting with AI girlfriend characters. React frontend + FastAPI backend + MongoDB + RunPod-hosted Ollama (70B) for LLM + RunPod Juggernaut for images.

## Stack

- **Frontend**: React 18 (in `frontend/`) - dev server proxies to backend at `localhost:8000`.
- **Backend**: FastAPI + motor (async MongoDB) (in `backend/`).
- **DB**: MongoDB - `characters`, `users`, `messages`, `facts`, `summaries`, `relationships`, `app_settings`.
- **LLM**: Ollama (provider switchable: RunPod or local) - default `dolphin-llama3:70b`.
- **Images**: RunPod Serverless (Juggernaut). Triggered by simple keyword detection in user messages.

## Prerequisites

- Python 3.11+ (tested on 3.13)
- Node.js 18+
- MongoDB running locally on `mongodb://localhost:27017`
- A RunPod-hosted Ollama endpoint URL + API key (or local Ollama for dev)
- A RunPod Juggernaut serverless endpoint id + API key (optional - text chat works without it)

## Setup

1. Copy `backend/.env.example` to `backend/.env` and fill in the RunPod URLs and keys.
2. Install backend deps:
   ```pwsh
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r backend\requirements.txt
   ```
3. Install frontend deps:
   ```pwsh
   cd frontend
   npm install
   ```

## Run

Easiest: `scripts\start-app.bat` (Windows). It launches MongoDB, the backend (uvicorn), and the frontend (npm).

Manually:

```pwsh
# backend
cd backend
..\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

```pwsh
# frontend
cd frontend
npm start
```

- API: http://localhost:8000  (docs at `/docs`)
- Web:  http://localhost:3000

On first boot the backend seeds 3 example characters (Aria, Riley, Naomi).

## API surface

| Endpoint | Purpose |
| --- | --- |
| `GET  /health` | `{ ollama_available, active_provider }` |
| `POST /api/users` | Create user, returns `{ user_id, name }` |
| `GET  /api/users/{user_id}` | Fetch user |
| `GET  /api/companions` | List companions (rich character payload) |
| `GET  /api/companions/{name}` | Get one |
| `POST /api/companions` | Create (admin) |
| `PUT  /api/companions/{original_name}` | Update (admin) |
| `DELETE /api/companions/{name}` | Delete (admin) |
| `POST /api/chat/{user_id}/{companion_name}` | Dual-mode: SSE for text, JSON when image generated |
| `GET  /api/users/{user_id}/companions/{name}/messages?limit&before` | Paginated history |
| `POST /api/users/{user_id}/companions/{name}/start-conversation` | LLM-generated opening line |
| `GET  /api/users/{user_id}/companions/{name}/relationship` | `{ intimacy_level: 0-5 }` |
| `GET  /api/llm-provider` / `POST /api/llm-provider` | Read/switch active Ollama provider |

## Memory

After each chat response, FastAPI BackgroundTasks runs:
- **Fact extraction** every 30 messages - strict-JSON prompt; lenient parser; upserts to `facts`.
- **Summarization** every 50 messages once total > 50 - 3-sentence summary saved to `summaries`, old messages pruned (keep latest 20).

## Tests

```pwsh
cd backend
..\.venv\Scripts\python.exe -m pytest -q
```

Uses `mongomock-motor`; no Mongo required. Mocks Ollama and RunPod.

## Image generation

Trigger words: `show me`, `pic`, `picture`, `selfie`, `photo`, `send me`, `your face`, etc. (see `image_service.py`). The backend builds the prompt from `character.image_prompt_base + appearance + scene hint` and calls RunPod's `runsync` endpoint, with polling fallback for queued jobs.
