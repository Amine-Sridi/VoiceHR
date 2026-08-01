# VoiceHR v0 — Module Overview

**Deadline:** Friday, August 13, 2026  
**Deliverable:** Local end-to-end MVP  
**Agent name:** Sarah

---

## What VoiceHR Does

VoiceHR conducts short, structured voice interviews (10–12 min) to assess whether a candidate can communicate fluently in English or French. After each interview it produces a language score, a recruiter report, an interview recording, and a speaker-labelled transcript. It supports recruitment decisions; it does not automatically accept or reject candidates.

---

## Module Map

```
Admin                              Candidate
  │                                   │
  ▼                                   ▼
[01] Admin Invite Page          [02] Candidate Interview Page
  │  generates session/token          │  validates token, consent, mic test
  │                                   │
  └───────── interview link ──────────┘
                                       │
                        ┌──────────────┘
                        ▼
               [03] Interview Engine (Sarah)
                        │  conducts 4-task voice interview
                        │
                        ├──────────────────────────────────┐
                        ▼                                  ▼
              [04] Recording &                    (turn events, task markers)
                  Transcription
                        │  audio file + transcript JSON
                        ▼
              [05] Evaluation Engine
                        │  scores 5 dimensions → report JSON
                        │
                  ┌─────┴──────┐
                  ▼            ▼
          [06] Report    [07] Notification
               Page          Service
          (recruiter UI)   (admin email)

Shared infrastructure:
  [08] Database & Storage   — SQLite + local filesystem
  [09] Auth / Link Mgmt     — token generation, validation, expiry, retry
```

---

## Module Index

| # | Module | File | Primary role |
|---|---|---|---|
| 01 | Admin Invite Page | `01-admin-invite.md` | Frontend — link generation UI |
| 02 | Candidate Interview Page | `02-candidate-interview-page.md` | Frontend — consent, mic test, live interview |
| 03 | Interview Engine (Sarah) | `03-interview-engine.md` | Backend — AI voice agent, 4-task script |
| 04 | Recording & Transcription | `04-recording-transcription.md` | Backend — audio capture, storage, diarised transcript |
| 05 | Evaluation Engine | `05-evaluation-engine.md` | Backend — LLM scoring, report generation |
| 06 | Report Page | `06-report-page.md` | Frontend — recruiter-facing result viewer |
| 07 | Notification Service | `07-notification-service.md` | Backend — admin result email |
| 08 | Database & Storage | `08-database-storage.md` | Infrastructure — SQLite schema, file layout |
| 09 | Auth / Link Management | `09-auth-link-management.md` | Infrastructure — tokens, expiry, retry policy |

---

## Data Flow Summary

```
Admin fills form
  → [01] POST /api/sessions
      → [09] generate interview_token
      → [08] write session row
  ← interview URL returned to admin

Candidate opens link
  → [02] GET /api/sessions/{token}/status   [09] validates token
  → consent screen → mic test
  → [02] PATCH /api/sessions/{token}/start
  → [03] Interview Engine begins
      → [04] Recording starts
      → Sarah delivers 4 tasks (+ up to 2 follow-ups total)
      → [04] Transcript segments accumulate
  → [03] session.complete emitted
      → [04] Recording flushed to disk
      → [08] session marked completed

Report pipeline (async, target < 3 min)
  → [05] Evaluation Engine reads transcript
      → LLM scores 5 dimensions in parallel
      → [09] generate report_token
      → [08] write report row + report JSON to disk
  → [07] Notification Service sends admin email with report link

Recruiter opens report link
  → [06] GET /api/reports/{report_token}    [09] validates token
  → full report rendered with audio player and transcript
```

---

## Key Constraints (v0)

| Constraint | Value |
|---|---|
| Interview duration | 10–12 min (hard cap 20 min) |
| Tasks | 4 (fixed script) |
| Follow-ups | Max 2 per interview |
| Link TTL | 7 days |
| Candidate retries | 1 after technical interruption |
| Minimum tasks for scoring | 3 (else Inconclusive) |
| Report delivery target | < 3 minutes after interview end |
| Accuracy target | ≥ 80% match with human reviewer labels |
| Supported languages | English, French |
| Storage | Local filesystem only |
| Database | SQLite |

---

## Tech Stack (suggested, not mandated)

| Concern | Suggested |
|---|---|
| Runtime | Node.js (or Python) |
| Frontend | Vanilla HTML/JS or minimal React |
| Database | SQLite via `better-sqlite3` |
| Voice / TTS | ElevenLabs Conversational AI |
| STT | ElevenLabs built-in or OpenAI Whisper |
| LLM (evaluator) | Claude or GPT-4o |
| Email (dev) | Mailpit (local SMTP catcher) |
| Audio format | WebM (capture) → MP3 (serve) |

---

## Success Criteria

- [ ] Admin can generate English and French interview links.
- [ ] Expired, invalid, and completed links cannot start another interview.
- [ ] Candidate can test microphone and complete all 4 tasks.
- [ ] A disconnected candidate can retry once.
- [ ] Every valid interview produces a recording and transcript.
- [ ] Insufficient interviews return Inconclusive.
- [ ] Report follows the required structure (5 dimensions, evidence, metadata).
- [ ] Admin receives report email within 3 minutes.
- [ ] Automated results match human reviewer labels in ≥ 80% of test cases.
