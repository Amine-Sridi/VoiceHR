# Backend

FastAPI application running on `localhost:8000`. Handles all routing, token validation, WebSocket voice sessions via Pipecat, local evaluation via Ollama, and optional email dispatch.

---

## File Structure

```
backend/
├── api/
│   ├── routes/
│   │   ├── invite.py        # POST /api/invite
│   │   ├── interview.py     # GET + POST /api/interview/{token}
│   │   ├── session.py       # WebSocket /ws/interview/{token}
│   │   └── report.py        # GET /api/report/{token}, /admin/reports
│   └── deps.py              # Shared: get_db(), validate_token()
├── core/
│   ├── config.py            # Pydantic BaseSettings
│   └── security.py          # UUID generation, token helpers
├── services/
│   ├── agent.py             # Pipecat pipeline (Sarah voice agent)
│   ├── evaluator.py         # Ollama LLM scoring logic (swappable for Claude)
│   ├── transcriber.py       # faster-whisper STT helper
│   └── mailer.py            # Resend email dispatch (optional)
├── database.py              # Schema + init_db()
└── main.py                  # App entry, router registration, static files
```

---

## main.py

Entry point. Registers all routers, mounts static frontend files, and calls `init_db()` on startup.

```python
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from backend.database import init_db
from backend.api.routes import invite, interview, session, report

app = FastAPI(title="VoiceHR")

@app.on_event("startup")
def startup():
    init_db()

app.include_router(invite.router, prefix="/api")
app.include_router(interview.router, prefix="/api")
app.include_router(session.router)   # WebSocket — no /api prefix
app.include_router(report.router)

# Mount static files LAST to avoid shadowing API routes
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
```

> **Rule:** always register API routers before mounting static files.

---

## API Routes

### POST `/api/invite`

Creates a new interview record and returns a candidate link.

**Request body (Pydantic model):**
```python
class InviteRequest(BaseModel):
    candidate_name: str = Field(min_length=2, max_length=100)
    candidate_email: EmailStr
    language: Literal["en", "fr"]
```

**Logic:**
1. Generate `token` (UUID v4)
2. Set `expires_at = now + 7 days`
3. Insert into `interviews` table with `status = pending`
4. Return `{ "link": "http://localhost:8000/interview?token={token}", "expires_at": "..." }`

---

### GET `/api/interview/{token}`

Validates a token and returns candidate info for the interview page.

**Validation checks (in order):**
1. Token exists → else `404`
2. `expires_at` not passed → else `410 Gone`
3. `status == pending` → else `409 Conflict`

**Returns:**
```json
{ "candidate_name": "...", "language": "en" }
```

---

### POST `/api/interview/{token}/start`

Marks interview as active. Called by the frontend just before opening the WebSocket.

**Logic:**
1. Re-validate token (same checks as GET)
2. Update `status = active`, record `started_at`
3. Return a WebSocket URL using the request host and `ws`/`wss` scheme.

No Vapi credentials needed — the WebSocket URL is all the frontend requires.

---

### WebSocket `/ws/interview/{token}`

Core route. Opens a Pipecat voice pipeline for the duration of the interview.

```python
# backend/api/routes/session.py
from fastapi import APIRouter, WebSocket
from backend.services.agent import run_sarah_pipeline
from backend.services import process_interview

router = APIRouter()

@router.websocket("/ws/interview/{token}")
async def interview_session(websocket: WebSocket, token: str):
    await websocket.accept()
    transcript, audio_path = await run_sarah_pipeline(websocket, token)
    await websocket.close()
    # Process immediately — no webhook, no background delay
    await process_interview(token, transcript, audio_path)
```

`run_sarah_pipeline()` blocks until Sarah ends the conversation after Task 4 (or a disconnect). When it returns, the transcript and saved audio path are passed directly to `process_interview()`.

---

### GET `/api/report/{report_token}`

Returns full report JSON for the report page.

**Validation:** token must exist in `reports` table → else `404`

**Returns:** Full report object (all scores, evidence, strengths, concerns, stats)

---

### GET `/recordings/{filename}`

Serves local `.wav` audio files for the in-browser player on `report.html`.

```python
from fastapi.responses import FileResponse

@router.get("/recordings/{filename}")
async def serve_recording(filename: str):
    path = f"storage/recordings/{filename}"
    return FileResponse(path, media_type="audio/wav")
```

---

### GET `/admin/reports`

Fallback page listing all completed interviews and their report links. Plain HTML table. Used when email is not configured or fails.

---

### GET `/health`

```python
@router.get("/health")
def health():
    return {"status": "ok", "db": "connected", "ollama": check_ollama()}
```

---

## services/agent.py — Pipecat Pipeline

Builds and runs the Sarah voice agent for one interview session.

```python
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.services.whisper import WhisperSTTService
from pipecat.services.kokoro import KokoroTTSService
from pipecat.services.ollama import OllamaLLMService
from pipecat.transports.websocket import WebsocketServerTransport

async def run_sarah_pipeline(websocket, token: str):
    transport = WebsocketServerTransport(websocket=websocket)

    stt = WhisperSTTService(model="base")          # local faster-whisper
    llm = OllamaLLMService(
        model="llama3.3",
        base_url="http://localhost:11434",
        system_prompt=get_sarah_prompt(language)   # EN or FR
    )
    tts = KokoroTTSService(voice="af_heart")       # natural-sounding female voice

    pipeline = Pipeline([transport.input(), stt, llm, tts, transport.output()])
    runner = PipelineRunner()
    await runner.run(pipeline)

    return pipeline.transcript, pipeline.audio_path
```

**Install:**
```bash
pip install "pipecat-ai[whisper,kokoro,ollama]"
```

---

## services/evaluator.py — Local LLM Scorer

Sends the interview transcript to Ollama for CEFR scoring. Interface is identical to the Claude version — swap the implementation, not the callers.

```python
import httpx

OLLAMA_URL = "http://localhost:11434/api/generate"

async def evaluate(transcript: list[dict], language: str) -> dict:
    prompt = build_eval_prompt(transcript, language)

    async with httpx.AsyncClient(timeout=60.0) as client:
        res = await client.post(OLLAMA_URL, json={
            "model": "llama3.3",
            "prompt": prompt,
            "stream": False,
            "format": "json"   # Ollama structured output
        })

    raw = res.json()["response"]
    return parse_scores(raw)
```

**To switch to Claude for production**, replace the body of `evaluate()`:

```python
import anthropic

async def evaluate(transcript: list[dict], language: str) -> dict:
    client = anthropic.AsyncAnthropic()
    msg = await client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1000,
        messages=[{"role": "user", "content": build_eval_prompt(transcript, language)}]
    )
    return parse_scores(msg.content[0].text)
```

No other files change.

---

## core/config.py

Pydantic `BaseSettings` validates env vars at startup. Most are optional in the testing stack.

```python
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # Testing stack — all optional
    ollama_model: str = "llama3.3"
    ollama_base_url: str = "http://localhost:11434"
    whisper_model: str = "base"

    # Production stack — required when switching
    anthropic_api_key: Optional[str] = None
    vapi_private_key: Optional[str] = None
    vapi_public_key: Optional[str] = None
    vapi_assistant_en: Optional[str] = None
    vapi_assistant_fr: Optional[str] = None

    # Optional always
    resend_api_key: Optional[str] = None
    admin_email: Optional[str] = None
    base_url: str = "http://localhost:8000"

    class Config:
        env_file = ".env"

settings = Settings()
```

---

## api/deps.py

```python
import sqlite3
from datetime import datetime
from fastapi import Depends, HTTPException

def get_db():
    conn = sqlite3.connect("voicehr.db")
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def validate_interview_token(token: str, db=Depends(get_db)):
    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Invalid token")
    if row["expires_at"] < datetime.utcnow().isoformat():
        raise HTTPException(status_code=410, detail="Link expired")
    if row["status"] != "pending":
        raise HTTPException(status_code=409, detail="Interview already used or active")
    return row
```

---

## Important Implementation Rules

- **Always use parameterized queries.** Never interpolate variables into SQL strings.
- **Always use `async` HTTP clients.** Use `httpx.AsyncClient` for Ollama and Resend calls.
- **Mount static files last** in `main.py` to prevent shadowing API routes.
- **One evaluator call per interview.** Gate on `status != completed` before calling `evaluate()`.
- **evaluator.py is the only file that changes** when switching from Ollama to Claude. Keep all other services unaware of which LLM is in use.
