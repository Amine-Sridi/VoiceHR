# Environment

Setup guide for running VoiceHR locally with the free testing stack (Pipecat + Ollama). No cloud accounts required.

---

## System Requirements

| Requirement | Minimum | Recommended |
|---|---|---|
| OS | macOS 12+, Ubuntu 22+, Windows 11 (WSL2) | macOS (Apple Silicon) or Linux |
| Python | 3.11 | 3.12 |
| RAM | 8 GB | 16 GB |
| Disk | 10 GB free | 20 GB free |
| CPU | Any modern x64 or ARM | Apple M1/M2 or recent AMD/Intel |
| GPU | Not required | CUDA GPU speeds up Whisper significantly |

> **Note on Windows:** Pipecat and faster-whisper work on Windows via WSL2. Running natively (cmd/PowerShell) is not tested. Use WSL2 or a Linux VM.

---

## Step-by-Step Setup

### 1. Install Python 3.11+

```bash
# macOS (via Homebrew)
brew install python@3.12

# Ubuntu
sudo apt update && sudo apt install python3.12 python3.12-venv python3-pip
```

Verify: `python3 --version`

### 2. Clone the repo and create a virtual environment

```bash
git clone <repo-url>
cd voicehr
python3 -m venv .venv
source .venv/bin/activate       # Windows WSL2: same
# Windows native: .venv\Scripts\activate
```

### 3. Install Python dependencies

```bash
pip install --upgrade pip
pip install fastapi uvicorn aiofiles httpx "pydantic[email]" pydantic-settings
pip install "pipecat-ai[whisper,kokoro,ollama,elevenlabs]"
```

Full dependency list for reference:

```
fastapi
uvicorn[standard]
aiofiles
httpx
pydantic[email]
pydantic-settings
pipecat-ai[whisper,kokoro,ollama,elevenlabs]
```

### 4. Install and start Ollama

```bash
# macOS / Linux
curl -fsSL https://ollama.ai/install.sh | sh

# Windows: download installer from https://ollama.ai/download
```

Pull the model (one-time, ~4.7 GB):

```bash
ollama pull llama3.3
```

Start the Ollama server (runs in background):

```bash
ollama serve
# Verify: curl http://localhost:11434/api/tags
```

On macOS, Ollama auto-starts after install. On Linux, you may need to run `ollama serve` manually or set up a systemd service.

### 5. Create your .env file

```bash
cp .env.example .env
```

For local testing, the defaults in `.env.example` work without modification. No keys needed.

### 6. Run the server

```bash
python -m uvicorn backend.main:app --reload --port 8000
```

Open: [http://localhost:8000/admin](http://localhost:8000/admin)

---

## .env Reference

### Gemini Evaluation and Live Transcription

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=
GEMINI_EVALUATION_MODEL=gemini-3.1-flash-lite-preview
GEMINI_LIVE_ENABLED=true
GEMINI_LIVE_MODEL=gemini-3.1-flash-live-preview
GEMINI_LIVE_VOICE=Kore
```

### Testing Stack (all have defaults — no editing needed)

```env
# Ollama
OLLAMA_MODEL=llama3.3
OLLAMA_BASE_URL=http://localhost:11434
WHISPER_MODEL=base

# ElevenLabs TTS (optional — replaces Kokoro)
ELEVENLABS_API_KEY=sk_...
ELEVENLABS_VOICE_ID=EXAVITQu4vr4xnSDxMaL

# App
BASE_URL=http://localhost:8000
```

### Production Stack (add when switching to Vapi + Claude)

```env
# Claude API
ANTHROPIC_API_KEY=sk-ant-...

# Vapi
VAPI_PRIVATE_KEY=vapi_...
VAPI_PUBLIC_KEY=pk_...
VAPI_ASSISTANT_EN=asst_...
VAPI_ASSISTANT_FR=asst_...

# Resend (optional — skip to use /admin/reports fallback)
RESEND_API_KEY=re_...
ADMIN_EMAIL=you@example.com

# Update when using ngrok
BASE_URL=https://YOUR_NGROK_URL.ngrok.io
```

### .env.example (commit this, not .env)

```env
# === Testing Stack (no accounts needed) ===
OLLAMA_MODEL=llama3.3
OLLAMA_BASE_URL=http://localhost:11434
WHISPER_MODEL=base
# Optional ElevenLabs TTS
# ELEVENLABS_API_KEY=
# ELEVENLABS_VOICE_ID=EXAVITQu4vr4xnSDxMaL
BASE_URL=http://localhost:8000

# === Production Stack (fill in when switching) ===
# ANTHROPIC_API_KEY=
# VAPI_PRIVATE_KEY=
# VAPI_PUBLIC_KEY=
# VAPI_ASSISTANT_EN=
# VAPI_ASSISTANT_FR=
# RESEND_API_KEY=
# ADMIN_EMAIL=
```

---

## Whisper Model Selection

Trade-off between speed and accuracy. Change via `WHISPER_MODEL` in `.env`.

| Model | Size | RAM | Speed (CPU) | Recommended For |
|---|---|---|---|---|
| `tiny` | 75 MB | ~1 GB | Very fast | Quick prototyping only |
| `base` | 145 MB | ~1 GB | Fast | **Default — good balance** |
| `small` | 465 MB | ~2 GB | Moderate | Better FR accuracy |
| `medium` | 1.5 GB | ~5 GB | Slow on CPU | GPU users only |

For French interviews, `small` or `medium` is noticeably more accurate than `base`.

---

## Ollama Model Selection

Change via `OLLAMA_MODEL` in `.env`.

| Model | Size | RAM | Quality | Best For |
|---|---|---|---|---|
| `llama3.3` | ~4.7 GB | 8 GB | Good | **Default** |
| `mistral` | ~4.1 GB | 6 GB | Good | Lower-RAM machines |
| `phi4` | ~2.2 GB | 4 GB | Moderate | Very low RAM |
| `llama3.3:70b` | ~40 GB | 64 GB | Excellent | High-end GPU rigs |

> If Ollama responses are too slow (>15s per turn), switch to `mistral` or `phi4`.

## TTS Selection

Kokoro is the default local TTS. When `ELEVENLABS_API_KEY` is configured,
VoiceHR uses ElevenLabs `eleven_turbo_v2`. English uses Sarah
(`EXAVITQu4vr4xnSDxMaL`) and French uses Charlotte
(`XB0fDUnXU5powFXDhCwa`). If ElevenLabs cannot initialize, Kokoro remains the
automatic fallback.

---

## Verifying Everything Works

Run these checks before starting development:

```bash
# 1. FastAPI health check
curl http://localhost:8000/health
# Expected: {"status": "ok", "db": "connected", "ollama": true}

# 2. Ollama direct test
curl http://localhost:11434/api/generate \
  -d '{"model":"llama3.3","prompt":"Say hello in one word.","stream":false}'
# Expected: JSON with "response": "Hello"

# 3. Invite route
curl -X POST http://localhost:8000/api/invite \
  -H "Content-Type: application/json" \
  -d '{"candidate_name":"Test User","candidate_email":"test@test.com","language":"en"}'
# Expected: {"link":"http://localhost:8000/interview?token=...","expires_at":"..."}

# 4. Database file exists
ls -lh voicehr.db
# Expected: file present, > 0 bytes
```

---

## Common Problems

### `ModuleNotFoundError: No module named 'pipecat'`
You're not in the virtual environment. Run `source .venv/bin/activate` first.

### `ConnectionRefusedError` when starting interview
Ollama is not running. Run `ollama serve` in a separate terminal.

### `ollama pull` fails / hangs
Check your internet connection. The model is ~4.7 GB. Try `ollama pull mistral` (~4 GB) as a smaller alternative.

### Mic test shows no level (bar stays flat)
Browser blocked microphone access. Click the camera/mic icon in the address bar and allow access, then reload.

### `uvicorn: error: address already in use`
Something else is on port 8000. Either kill it (`lsof -ti:8000 | xargs kill`) or run on a different port: `--port 8001`.

### Static files not found (404 on `/admin`)
Make sure `frontend/` directory exists and contains `admin.html`. Check that `StaticFiles` is mounted last in `main.py`.

### Slow Sarah responses (> 10 seconds per turn)
Switch to a smaller model: `OLLAMA_MODEL=mistral` in `.env`. Also try `WHISPER_MODEL=tiny` to speed up STT.

---

## Directory Structure After Setup

```
voicehr/
├── .venv/               # virtual environment (gitignored)
├── voicehr.db           # SQLite database (gitignored)
├── storage/
│   ├── recordings/      # .wav files (gitignored)
│   └── transcripts/     # .json files (gitignored)
├── backend/
├── frontend/
├── tests/
├── .env                 # your local config (gitignored)
├── .env.example         # committed template
└── .gitignore
```

### Recommended .gitignore additions

```
.venv/
voicehr.db
storage/recordings/
storage/transcripts/
.env
__pycache__/
*.pyc
```
