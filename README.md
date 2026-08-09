# VoiceHR v0

**AI-powered voice interview system for language fluency assessment**

> Solo build · 5-day sprint · Deadline: August 13, 2026

---

## What It Does

VoiceHR conducts structured spoken interviews via a local AI voice agent (Sarah) and produces a CEFR-level language assessment report. It supports English and French interviews and runs entirely on your local machine — no cloud accounts or API keys required for testing.

### Output per interview
- Language score (A2 / B1 / B2 / C1) across 5 weighted dimensions
- Recruiter report with strengths, concerns, and timestamped evidence
- Full interview recording (stored locally as `.wav`)
- Speaker-labelled transcript with timestamps
- Admin email with result and secure report link (optional — Resend free tier)

### What it does NOT do (v0 scope)
- No deployment or production hosting — local only
- No automated invitation emails
- No ATS integration, scheduling, video, or identity verification
- No multi-company or multi-admin support
- No automatic candidate rejection

---

## Tech Stack

### Testing Stack (fully free, no accounts needed)

| Layer | Tool | Cost |
|---|---|---|
| Voice orchestration | Pipecat (open source) | Free |
| Speech-to-text | faster-whisper (local) | Free |
| Text-to-speech | Kokoro TTS (via Pipecat) | Free |
| LLM Evaluator | Ollama + Llama 3.3 (local) | Free |
| Audio transport | WebSockets (built-in) | Free |
| Backend | FastAPI + Python | Free |
| Database | SQLite | Free |
| File Storage | Local filesystem | Free |
| Frontend | Plain HTML + JS | Free |
| Runtime | Uvicorn (localhost:8000) | Free |

### Production Stack (swap in when workflow is validated)

| Layer | Tool | Cost |
|---|---|---|
| Voice agent | Vapi.ai | Free trial ($10 credit) |
| LLM Evaluator | Claude API (Sonnet 4.6) | ~$0.003/interview |
| Email | Resend.com | Free (100/day) |

---

## Quick Start (Testing Stack)

### Prerequisites
- Python 3.11+
- [Ollama](https://ollama.ai) installed

### Install & Run

```bash
git clone <repo>
cd voicehr
cp .env.example .env          # no keys needed for local testing

pip install fastapi uvicorn aiofiles httpx python-dotenv "pydantic[email]"
pip install "pipecat-ai[whisper,kokoro]"

ollama pull llama3.3           # ~4.7GB, one-time download

python -m uvicorn backend.main:app --reload --port 8000
```

Then open: [http://localhost:8000/admin](http://localhost:8000/admin)

---

## Project Structure

```
voicehr/
├── backend/
│   ├── api/
│   │   ├── routes/
│   │   │   ├── invite.py        # POST /api/invite
│   │   │   ├── interview.py     # GET + POST /api/interview/{token}
│   │   │   ├── session.py       # WebSocket /ws/interview/{token}
│   │   │   └── report.py        # GET /api/report/{token}
│   │   └── deps.py              # Shared: get_db(), validate_token()
│   ├── core/
│   │   ├── config.py            # Pydantic settings from .env
│   │   └── security.py          # UUID generation, token helpers
│   ├── services/
│   │   ├── agent.py             # Pipecat pipeline (Sarah voice agent)
│   │   ├── evaluator.py         # Ollama / Claude scoring logic
│   │   ├── transcriber.py       # faster-whisper STT
│   │   └── mailer.py            # Resend email dispatch (optional)
│   ├── database.py              # SQLite schema + init_db()
│   └── main.py                  # App entry, router registration
├── frontend/
│   ├── admin.html
│   ├── interview.html
│   └── report.html
├── storage/
│   ├── recordings/              # .wav audio files
│   └── transcripts/             # .json transcript files
├── tests/
│   └── test_evaluator.py
├── .env.example
└── README.md                    # ← you are here
```

---

## Documentation Index

| File | Covers |
|---|---|
| [architecture.md](./architecture.md) | System design, data flow, tech decisions |
| [backend.md](./backend.md) | FastAPI routes, WebSocket session, services |
| [frontend.md](./frontend.md) | Admin, interview, and report pages |
| [agent.md](./agent.md) | Pipecat + Sarah setup, prompts (EN + FR) |
| [evaluator.md](./evaluator.md) | Ollama scoring logic, dimensions, output format |
| [database.md](./database.md) | SQLite schema, all tables, column reference |
| [edge-cases.md](./edge-cases.md) | Error states, retry logic, fallbacks |
| [sprint-plan.md](./sprint-plan.md) | 5-day build plan with daily deliverables |
| [environment.md](./environment.md) | Setup, .env reference, running locally |

---

## Success Criteria (v0 complete when all pass)

1. Admin can generate EN and FR interview links
2. Expired, invalid, and completed links are blocked
3. Candidate can test mic and complete all 4 tasks
4. Disconnected candidate can retry once
5. Every valid interview produces a recording and transcript
6. Insufficient interviews return "Inconclusive"
7. Report renders all 9 required fields
8. Automated scores match human labels ≥ 80% on 5 test interviews
9. Full interview cycle completes end-to-end with zero external API calls
