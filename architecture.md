# Architecture

## System Overview

VoiceHR is a locally-hosted web application. There is no cloud deployment in v0. All data (recordings, transcripts, reports) stays on the machine running the server. In the testing stack, there are **zero outbound API calls** — all AI runs locally via Pipecat and Ollama.

---

## Component Map

```
┌──────────────┐     ┌──────────────────────────────────────────────┐
│   Browser    │────▶│           FastAPI (localhost:8000)            │
│  (Admin /    │     │                                              │
│  Candidate)  │◀────│  Routes → Services → SQLite / Storage       │
└──────┬───────┘     └──────────────┬───────────────────────────────┘
       │                            │ WebSocket
       │ WebSocket                  ▼
       │ (audio stream)   ┌─────────────────────┐
       └─────────────────▶│  Pipecat Pipeline   │
                          │  (services/agent.py) │
                          └──┬──────┬────────┬──┘
                             │      │        │
                   ┌─────────▼─┐  ┌─▼──────┐ │ ┌──────────────┐
                   │  faster-  │  │ Ollama │ │ │  Kokoro TTS  │
                   │  whisper  │  │(LLM)   │ │ │  (voice out) │
                   │  (STT)    │  └────────┘ │ └──────────────┘
                   └───────────┘             │
                                    ┌────────▼──────┐
                                    │  Evaluator    │
                                    │  (Ollama LLM) │
                                    └───────────────┘
```

---

## Data Flow (Step by Step)

### 1. Invite
1. Admin opens `admin.html` at `http://localhost:8000/admin`
2. Fills form (name, email, language) → `POST /api/invite`
3. Backend generates UUID token, inserts row into `interviews` table
4. Returns interview URL: `http://localhost:8000/interview?token={UUID}`
5. Admin copies link and sends to candidate manually

### 2. Interview Start
1. Candidate opens link → `GET /api/interview/{token}`
2. Backend validates token (exists, not expired, not used)
3. Candidate passes consent + mic test in browser
4. Click "Start" → frontend opens a WebSocket to `ws://localhost:8000/ws/interview/{token}`
5. Backend marks status = `active`, launches Pipecat pipeline on the WebSocket

### 3. Interview Conduct
- Sarah (Pipecat) receives mic audio from browser over WebSocket
- faster-whisper transcribes speech in real time (local, no API call)
- Ollama LLM generates Sarah's responses based on the interview script
- Kokoro TTS synthesises Sarah's voice and streams audio back to browser
- Browser plays audio through the candidate's speakers
- All turns are logged in memory with timestamps

### 4. Post-Interview Processing
1. Sarah ends the conversation after Task 4 → Pipecat pipeline closes
2. WebSocket close event triggers `process_interview()` directly in FastAPI (no webhook, no ngrok)
3. `process_interview()`:
   - Saves recorded audio to `/storage/recordings/{interview_id}.wav`
   - Saves transcript JSON to `/storage/transcripts/{interview_id}.json` and SQLite
   - Calls `evaluator.evaluate(transcript)` via Ollama → scores computed
   - Generates `report_token` (new UUID), saves report to SQLite
   - Optionally sends admin email via Resend
4. Total time: target < 2 minutes from call end (all local)

### 5. Report Access
1. Admin visits `http://localhost:8000/report?token={REPORT_UUID}` (or gets it via email)
2. `report.html` fetches `GET /api/report/{report_token}`
3. Renders scores, evidence, audio player, full transcript

---

## Key Design Decisions

### Why Pipecat instead of Vapi?
Pipecat is the open-source Python framework that Vapi itself is built on. It runs entirely on localhost — no account, no API key, no webhook tunnel (ngrok) required. For testing the workflow, it is a direct functional replacement. When moving to production, swapping Pipecat for Vapi is a service-layer change only; the routes, database, and frontend stay identical.

### Why Ollama instead of Claude API?
Ollama runs any open-weight LLM locally with zero per-token cost. For validating the pipeline — does the evaluator receive the transcript, does it produce JSON scores, does the report render — local inference is sufficient. Scoring accuracy is lower than Claude but acceptable for workflow testing. Swap `evaluator.py` to use the Anthropic client once the flow is confirmed.

### Why WebSockets instead of a Vapi webhook?
With Vapi, the voice session lives in Vapi's cloud and POSTs back to your server when done — requiring ngrok in local dev. With Pipecat, the voice session runs inside your FastAPI process over a WebSocket. When the session ends, you process immediately in the same process. No tunnel, no public URL, no retry risk.

### Why SQLite?
v0 is local-only, single-admin, low volume. SQLite requires zero setup and keeps all data in one file. Easily replaced with PostgreSQL later without changing query logic (parameterized SQL throughout).

### Why Plain HTML + JS (No Framework)?
Eliminates build tooling complexity during a 5-day solo sprint. Three static pages with vanilla `fetch()` calls are fully sufficient for the scope.

### Why Separate `report_token`?
The `interview_token` is sent to the candidate. The `report_token` is only ever sent to the admin. Keeping them separate ensures a candidate can never guess the report URL from their own interview link.

---

## Service Dependency Matrix

| Service | Testing Stack | Production Stack | Failure Mode |
|---|---|---|---|
| Pipecat | ✅ Required | ❌ Replaced by Vapi | Interview cannot start |
| faster-whisper | ✅ Required | ❌ Replaced by Vapi STT | No transcript |
| Ollama (LLaMA 3.3) | ✅ Required | ❌ Replaced by Claude | No evaluation |
| Kokoro TTS | ✅ Required | ❌ Replaced by Vapi TTS | No voice output |
| Vapi.ai | ❌ Not used | ✅ Required | Interview cannot start |
| Claude API | ❌ Not used | ✅ Required | Report marked `manual-review-needed` |
| Resend | ⚪ Optional | ⚪ Optional | Admin checks `/admin/reports` fallback |
| ngrok | ❌ Not needed | ✅ Required (dev only) | Webhook never arrives |

---

## Security Notes (v0 Scope)

- No authentication on admin page — local-only access is the security model
- Tokens are UUIDs (v4) — 122 bits of entropy, not guessable
- Report tokens are separate from interview tokens
- No PII leaves the machine in the testing stack
- SQL injection prevented via parameterized queries throughout
