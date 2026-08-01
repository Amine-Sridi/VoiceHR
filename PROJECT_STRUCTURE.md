# VoiceHR v0 — Project Structure

> Adapted from the opencode agent template.  
> Model assignments are tuned for cost-efficiency within the Go subscription limits.

---

```
voicehr/
│
├── AGENT.md                          # Project context: app purpose, session lifecycle, language rules (EN/FR),
│                                     # token formats, scoring dimensions, Inconclusive conditions, 3-min SLA
├── AGENT.local.md                    # ElevenLabs API key, SMTP credentials, local BASE_URL, DATA_DIR,
│                                     # Mailpit port — gitignored, never committed
│
├── .agent/
│   ├── config.json                   # Model assignments per agent, retry policy, timeout budgets,
│   │                                 # parallelism settings for evaluation, tool permissions per subagent
│   │
│   ├── rules/
│   │   ├── session-lifecycle.md      # Status enum, valid transitions, expiry TTL (7 days),
│   │   │                             # retry policy (1 per session), Inconclusive thresholds
│   │   ├── scoring.md                # 5 dimensions + weights, score-to-result mapping,
│   │   │                             # confidence level thresholds, evidence item format
│   │   ├── interview-script.md       # Canonical EN/FR task texts, follow-up budget (max 2 global),
│   │   │                             # follow-up trigger rules (<30 s or off-topic), opinion topic pool
│   │   ├── transcript-format.md      # Segment JSON schema, required fields (speaker, task, start_ms,
│   │   │                             # end_ms, text), speaker label values (SARAH / CANDIDATE)
│   │   └── token-rules.md            # Token generation spec (32-byte base64url), interview vs report
│   │                                 # token distinction, report token has no expiry in v0
│   │
│   ├── skills/
│   │   ├── voice-session/
│   │   │   └── SKILL.md              # ElevenLabs Conversational AI setup, WebSocket session init,
│   │   │                             # barge-in handling decision tree (native vs browser VAD fallback),
│   │   │                             # language/voice ID selection for EN vs FR
│   │   ├── transcription/
│   │   │   └── SKILL.md              # Provider-native transcript → Whisper+pyannote → script-reconstruction
│   │   │                             # fallback order; speaker attribution without diarisation; MP3 conversion
│   │   ├── evaluation/
│   │   │   └── SKILL.md              # Per-dimension LLM call pattern, parallel execution with Promise.all,
│   │   │                             # retry-once on timeout, null-dimension fallback, pronunciation proxy logic
│   │   └── report-assembly/
│   │       └── SKILL.md              # Full post-interview pipeline walkthrough: transcript read →
│   │                                 # dimension scoring → report JSON write → DB update → email trigger
│   │
│   └── subagents/
│       ├── sarah-agent.md            # Role: real-time voice interviewer. Runs the 4-task script,
│       │                             # manages follow-up counter, emits turn events.
│       │                             # Model: fast/cheap (e.g. claude-haiku or gpt-4o-mini) — latency-critical.
│       │                             # Tools: ElevenLabs WS, session DB write (follow-up counter only).
│       ├── evaluator-agent.md        # Role: score all 5 dimensions from transcript JSON.
│       │                             # Model: claude-sonnet or gpt-4o — accuracy-critical, async, not latency-critical.
│       │                             # Tools: read transcript file, read rubric files, write report JSON. No web access.
│       ├── transcription-agent.md    # Role: produce speaker-labelled transcript from audio + turn events.
│       │                             # Model: Whisper (STT) — no LLM token cost. Falls back to provider transcript.
│       │                             # Tools: read recording file, write transcript JSON, update session DB.
│       └── orchestrator.md           # Role: event router and state machine. Dispatches subagents on session events,
│                                     # enforces 3-min SLA, triggers notification after report is written.
│                                     # Model: none (pure logic, no LLM calls). Owns the event bus.
│
├── server/                           # Node.js Express backend
│   ├── index.js                      # App entry point: mounts routes, starts HTTP server, initialises DB
│   ├── config.js                     # Reads .env: PORT, BASE_URL, DATA_DIR, SMTP_*, ELEVENLABS_API_KEY
│   │
│   ├── routes/
│   │   ├── sessions.js               # POST /api/sessions, GET /api/sessions/:token/status,
│   │   │                             # PATCH /api/sessions/:token/consent|start|retry|complete
│   │   ├── reports.js                # GET /api/reports/:token
│   │   ├── recordings.js             # GET /api/recordings/:sessionId.mp3 (range-request capable)
│   │   └── internal.js               # POST /internal/notify (evaluation engine → notification trigger)
│   │
│   ├── middleware/
│   │   ├── validateInterviewToken.js # Looks up token, enforces expiry + status guards, attaches session to req
│   │   └── validateReportToken.js    # Looks up report_token, 404 on miss
│   │
│   ├── db/
│   │   ├── index.js                  # Opens SQLite connection via better-sqlite3, runs migrations on startup
│   │   ├── migrations/
│   │   │   └── 001_initial_schema.sql # sessions, reports, notifications tables + indexes
│   │   └── dal.js                    # Data access layer: createSession, getSessionByToken, updateSessionStatus,
│   │                                 # markSessionCompleted, createReport, getReportByToken, logNotification, expireOldSessions
│   │
│   ├── services/
│   │   ├── tokenService.js           # generateToken() → 32-byte base64url; buildInterviewUrl(); buildReportUrl()
│   │   ├── voiceSession.js           # ElevenLabs WS client: initSession, sendText, stopSpeaking, closeSession
│   │   ├── recordingService.js       # Start/stop MediaRecorder bridge, flush WebM to disk, convert to MP3
│   │   ├── transcriptionService.js   # Calls provider transcript API or Whisper; merges with script events;
│   │   │                             # writes transcripts/{session_id}.json
│   │   ├── evaluationService.js      # Reads transcript, runs 5 parallel LLM calls with rubrics,
│   │   │                             # computes weighted score, writes reports/{session_id}.json
│   │   └── notificationService.js    # Renders email body, sends via nodemailer, logs to notifications table
│   │
│   └── workers/
│       └── evaluationWorker.js       # Background job: listens for session.complete, calls evaluationService,
│                                     # then notificationService — enforces 3-min SLA via timeout guard
│
├── client/                           # Vanilla HTML + JS frontend (no build step required)
│   ├── index.html                    # Redirects to /admin or serves root
│   ├── admin/
│   │   ├── index.html                # Admin invite page: name, email, language form + generated link display
│   │   ├── admin.js                  # Form validation, POST /api/sessions, copy-link logic, state machine
│   │   └── admin.css
│   ├── interview/
│   │   ├── index.html                # Candidate interview page shell (token read from URL path)
│   │   ├── interview.js              # Token validation, page-state machine (consent → mic → active → done),
│   │   │                             # mic test (getUserMedia + AnalyserNode), WS connection to voice session,
│   │   │                             # progress display, retry prompt, VAD barge-in fallback
│   │   └── interview.css
│   └── report/
│       ├── index.html                # Recruiter report page shell
│       ├── report.js                 # Fetches GET /api/reports/:token, renders all sections,
│       │                             # wires timestamp clicks to <audio> currentTime, highlights active segment
│       └── report.css
│
├── config/
│   ├── rubrics/
│   │   ├── en/
│   │   │   ├── 01-interaction.txt    # Rubric text for "Interaction and comprehension" (EN) — injected into evaluator prompt
│   │   │   ├── 02-fluency.txt
│   │   │   ├── 03-grammar.txt
│   │   │   ├── 04-vocabulary.txt
│   │   │   └── 05-pronunciation.txt
│   │   └── fr/
│   │       ├── 01-interaction.txt    # French equivalents of all rubrics
│   │       ├── 02-fluency.txt
│   │       ├── 03-grammar.txt
│   │       ├── 04-vocabulary.txt
│   │       └── 05-pronunciation.txt
│   └── scripts/
│       ├── en/
│       │   ├── tasks.json            # Canonical EN task prompts (tasks 1–4) + follow-up variants
│       │   └── opinion-topics.json   # ≥5 opinion topics (EN) for pseudo-random task 3 selection
│       └── fr/
│           ├── tasks.json            # Canonical FR task prompts
│           └── opinion-topics.json   # ≥5 opinion topics (FR)
│
├── prompts/
│   ├── sarah_system.txt              # Sarah's real-time turn-manager system prompt: role, script awareness,
│   │                                 # follow-up rules, barge-in behaviour, language constraint
│   ├── evaluator_system.txt          # Evaluator system prompt: JSON-only output, candidate-turns-only scope,
│   │                                 # B2-estimate disclaimer, evidence format instructions
│   ├── evaluator_user.txt            # Evaluator user prompt template: {dimension}, {rubric}, {language},
│   │                                 # {candidate_segments} placeholders
│   └── inconclusive_report.txt       # Template for the minimal Inconclusive report (no dimension scores)
│
├── schemas/
│   ├── session_schema.json           # JSON Schema for the sessions DB record shape (for validation/docs)
│   ├── transcript_schema.json        # JSON Schema for transcripts/{session_id}.json segment array
│   └── report_schema.json            # JSON Schema for reports/{session_id}.json full report object
│
├── data/                             # Runtime data — gitignored
│   ├── voicehr.db                    # SQLite database
│   ├── recordings/                   # {session_id}.webm + {session_id}.mp3
│   ├── transcripts/                  # {session_id}.json
│   └── reports/                      # {session_id}.json
│
├── tests/
│   ├── fixtures/
│   │   ├── sample_transcripts/       # Pre-made transcript JSONs for evaluation unit tests
│   │   └── sample_sessions/          # Seed DB rows for integration tests
│   ├── test_token_service.js         # Token generation, URL construction, expiry logic
│   ├── test_session_lifecycle.js     # Status transitions, retry guard, expiry enforcement
│   ├── test_evaluation_engine.js     # Dimension scoring, weighted average, result mapping, Inconclusive path
│   ├── test_transcription_service.js # Speaker attribution, segment merge, metadata computation
│   └── test_notification_service.js  # Email render, SMTP send, retry-once on failure
│
├── .env.example                      # Template: PORT, BASE_URL, DATA_DIR, SMTP_*, ELEVENLABS_API_KEY, ADMIN_EMAIL
├── .gitignore                        # /data, AGENT.local.md, .env, node_modules
├── package.json
└── .symlinks/
    └── CLAUDE.md -> ../../AGENT.md   # Alias so opencode's /CLAUDE.md lookup resolves to AGENT.md
```

---

## Model Assignment Rationale

The Go subscription has limited monthly token budget. Assignments are split by latency vs. accuracy need:

| Subagent | Task | Model | Why |
|---|---|---|---|
| `sarah-agent` | Real-time turn management, follow-up decisions | **claude-haiku-3-5** or gpt-4o-mini | Sub-1.5 s latency required; decisions are rule-bounded (script + follow-up counter); cheapest capable model |
| `evaluator-agent` | Score 5 dimensions from transcript | **claude-sonnet-4-5** | Async, no latency pressure; accuracy is the 80% success criterion; 5 parallel calls max per interview |
| `transcription-agent` | STT + speaker attribution | **Whisper** (no LLM tokens) | Zero LLM cost; provider-native when available |
| `orchestrator` | Event routing, state machine, SLA guard | **No LLM** (pure Node.js logic) | Zero token cost; deterministic dispatch |

### Cost ceiling per interview

```
Sarah (turn manager):   ~8–12 LLM turns × ~300 tokens avg = ~3 000 tokens  → haiku rate
Evaluator:              5 parallel calls × ~2 000 tokens avg = ~10 000 tokens → sonnet rate
Transcription:          0 LLM tokens (Whisper)
Orchestrator:           0 LLM tokens
```

Total per completed interview: ~3 000 haiku tokens + ~10 000 sonnet tokens — well within Go limits for typical demo/test volumes.

---

## Key `.agent/config.json` Fields

```json
{
  "subagents": {
    "sarah": {
      "model": "claude-haiku-3-5",
      "max_tokens": 256,
      "temperature": 0.4,
      "timeout_ms": 1500,
      "retry": 1
    },
    "evaluator": {
      "model": "claude-sonnet-4-5",
      "max_tokens": 1024,
      "temperature": 0.2,
      "parallel_dimensions": true,
      "retry": 1,
      "timeout_ms": 30000
    },
    "transcription": {
      "provider": "whisper",
      "fallback": "elevenlabs_native",
      "retry": 1
    },
    "orchestrator": {
      "model": null,
      "sla_report_ms": 180000
    }
  },
  "scoring": {
    "inconclusive_min_tasks": 3,
    "inconclusive_min_candidate_ms": 180000,
    "followup_max": 2,
    "followup_min_duration_ms": 30000
  },
  "session": {
    "link_ttl_days": 7,
    "max_retries": 1,
    "session_timeout_ms": 1200000,
    "silence_reprompt_ms": 8000
  }
}
```

---

## Environment Variables (`.env.example`)

```bash
# Server
PORT=3000
BASE_URL=http://localhost:3000
DATA_DIR=./data

# Voice provider
ELEVENLABS_API_KEY=
ELEVENLABS_VOICE_ID_EN=
ELEVENLABS_VOICE_ID_FR=
ELEVENLABS_AGENT_ID=

# LLM (evaluator + sarah turn manager)
ANTHROPIC_API_KEY=
# or: OPENAI_API_KEY=

# Email
SMTP_HOST=localhost
SMTP_PORT=1025
SMTP_USER=
SMTP_PASS=
SMTP_FROM=VoiceHR <noreply@voicehr.local>
ADMIN_EMAIL=admin@example.com
```

---

## Gitignore Additions

```
# Runtime data
/data/

# Local agent config
AGENT.local.md

# Environment
.env

# Node
node_modules/
```
