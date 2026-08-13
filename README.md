# VoiceHR

VoiceHR is a local, AI-assisted voice interview platform for English and French language assessments. An administrator creates an interview invitation, a candidate completes a structured spoken interview with Sarah, and the system produces a recruiter-facing assessment report.

The project is designed for local development and evaluation. It uses FastAPI, SQLite, browser WebSockets, local speech recognition, configurable text-to-speech, and configurable LLM providers.

## Features

- Admin interface for creating candidate invitations.
- Token-protected candidate interview links.
- English and French interview flows.
- Four structured assessment tasks with follow-up questions.
- Browser microphone capture over WebSockets.
- Local speech-to-text with faster-whisper.
- Kokoro or optional ElevenLabs text-to-speech.
- Optional Gemini Live native-audio conversations.
- Gemini or Ollama-backed report evaluation.
- Timestamped transcript and interview recording.
- Recruiter report with CEFR-oriented scoring and evidence.
- One retry for an interrupted candidate session.

## Architecture

```text
Browser
  | HTTP: admin, invite, report
  | WebSocket: live interview audio and events
  v
FastAPI application
  |-- SQLite interview and report data
  |-- Sarah interview pipeline
  |     |-- faster-whisper transcription
  |     |-- Kokoro or ElevenLabs TTS
  |     `-- optional Gemini Live audio transport
  `-- evaluator and optional email delivery
```

The default interview transport is local. Set `GEMINI_LIVE_ENABLED=true` and provide `GEMINI_API_KEY` to use Gemini Live for real-time audio conversations.

## Requirements

- Python 3.11 or newer.
- A modern browser with microphone support.
- 8 GB RAM minimum is recommended for local Whisper and Kokoro models.
- Ollama for fully local evaluation, or a Gemini API key for hosted evaluation.
- Native Windows is supported by the current development setup. WSL2 may be preferable for some audio/model dependencies.

## Installation

Clone the repository and create a virtual environment:

```bash
git clone <repository-url>
cd VoiceHR
python -m venv .venv
```

Activate the environment:

```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Create local configuration:

```bash
copy .env.example .env        # Windows
cp .env.example .env          # macOS/Linux
```

Never commit `.env`. Put secrets only in that local file.

## Configuration

The most important settings are:

```env
# Evaluation provider: gemini or ollama
LLM_PROVIDER=gemini
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash
GEMINI_EVALUATION_MODEL=gemini-3.1-flash-lite-preview

# Optional Gemini Live interview transport
GEMINI_LIVE_ENABLED=false
GEMINI_LIVE_MODEL=gemini-3.1-flash-live-preview
GEMINI_LIVE_VOICE=Kore

# Local models
OLLAMA_MODEL=llama3.3
OLLAMA_BASE_URL=http://localhost:11434
WHISPER_MODEL=base
KOKORO_VOICE_EN=af_heart
KOKORO_VOICE_FR=ff_siwis

# Optional hosted TTS
TTS_PROVIDER=auto
ELEVENLABS_API_KEY=

# Optional report email
RESEND_API_KEY=
ADMIN_EMAIL=

BASE_URL=http://localhost:8000
```

See [environment.md](environment.md) for the full configuration reference.

## Local Evaluation With Ollama

To avoid using a hosted evaluator, install Ollama, start it, and download the configured model:

```bash
ollama serve
ollama pull llama3.3
```

Then set:

```env
LLM_PROVIDER=ollama
```

Speech recognition still uses faster-whisper locally. TTS uses Kokoro unless an ElevenLabs key and provider configuration are supplied.

## Running the Application

Start the development server:

```bash
python -m uvicorn backend.main:app --reload --port 8000
```

Open the admin interface at:

```text
http://localhost:8000/admin
```

Typical workflow:

1. Create an invitation in the admin page.
2. Open the generated candidate link.
3. Grant microphone access and complete the interview.
4. Open the generated report from the admin reports page.

Useful endpoints:

| Endpoint | Purpose |
|---|---|
| `GET /admin` | Administrator interface |
| `GET /interview?token=...` | Candidate interview page |
| `GET /health` | Application and dependency status |
| `GET /admin/reports` | Reports fallback page |
| `GET /api/admin/reports` | Reports API |
| `WS /ws/interview/{token}` | Candidate audio session |

## Testing

Run the complete test suite:

```bash
python -m pytest -q
```

The tests cover database behavior, API routes, interview sessions, transcription, evaluation, reports, mail delivery, and integration flows.

## Project Layout

```text
backend/
  api/routes/       FastAPI HTTP and WebSocket routes
  core/             Settings and security helpers
  services/         Interview, model, transcription, evaluation, and mail services
  database.py       SQLite schema initialization
  main.py           FastAPI application entry point
frontend/           Admin, interview, report, and shared theme pages
storage/
  recordings/       Runtime WebM recordings
  transcripts/      Runtime JSON transcripts
.env.example        Safe configuration template
requirements.txt    Python dependencies
```

## Runtime Data and Privacy

The application creates `voicehr.db`, recordings, and transcripts while it runs. These files are local runtime data and are ignored by Git. They may contain candidate names, contact details, voice recordings, and assessment information.

Treat `.env`, the SQLite database, recordings, and transcripts as sensitive. Do not expose them publicly or commit them to source control.

## Troubleshooting

### Microphone access fails

Use `http://localhost:8000` in a supported browser and allow microphone access when prompted. Check that no other application has exclusively claimed the microphone.

### Sarah cannot be prepared

Check the backend terminal for missing model dependencies. Confirm that `python -m pip install -r requirements.txt` completed successfully and that the configured Whisper/TTS provider is available.

### Ollama evaluation fails

Confirm that Ollama is running and that the configured model exists:

```bash
ollama list
curl http://localhost:11434/api/tags
```

### Gemini Live disconnects

Gemini Live requires a valid API key and a stable network connection. Set `GEMINI_LIVE_ENABLED=false` to use the local browser-compatible transport while diagnosing Gemini connectivity.

### Chrome DevTools 404

Requests for `/.well-known/appspecific/com.chrome.devtools.json` are generated by Chrome DevTools. A `404` for that path is harmless and unrelated to interview WebSockets.

## Additional Documentation

- [Architecture](architecture.md)
- [Backend](backend.md)
- [Frontend](frontend.md)
- [Agent and prompts](agent.md)
- [Evaluator](evaluator.md)
- [Database](database.md)
- [Edge cases](edge-cases.md)
- [Environment reference](environment.md)
