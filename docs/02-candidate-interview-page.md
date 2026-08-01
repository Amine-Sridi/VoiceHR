# Module 02 — Candidate Interview Page

## Purpose

The single-page experience the candidate sees after opening their private interview link. It guides them from consent through microphone test, live interview, and a completion screen — with no information about the evaluation result.

---

## Responsibilities

- Validate and resolve the interview token on load; block access for expired, invalid, or already-completed tokens.
- Display candidate name and assessment language prominently.
- Present the recording and privacy notice and enforce explicit consent.
- Run a microphone access and quality test before the interview starts.
- Host the live interview session driven by `Module 03 — Interview Engine`.
- Show real-time progress (current task number, elapsed time).
- Render end state and completion message once the interview finishes.
- Surface a single retry prompt if a technical interruption occurs (network drop, browser crash) — one retry per session only.

---

## Page States

```
TOKEN_VALIDATION
    ↓ valid
CONSENT
    ↓ checkbox checked + button clicked
MIC_TEST
    ↓ mic confirmed OK
INTERVIEW_ACTIVE
    ↓ all tasks complete OR max duration reached
COMPLETED
```

Additional terminal states (no retry available from these):

```
TOKEN_INVALID    — token not found or malformed
TOKEN_EXPIRED    — link older than 7 days
SESSION_DONE     — interview already submitted
```

Retry state (accessible once from `INTERVIEW_ACTIVE`):

```
INTERVIEW_ACTIVE → INTERRUPTED → RETRY_PROMPT
    ↓ candidate clicks retry
INTERVIEW_ACTIVE  (session resumes, recording continues)
```

---

## UI Components

### Consent Screen
- Candidate name (read from session, not editable)
- Selected language badge
- Recording and privacy notice (full text, scrollable)
- Consent checkbox — required to proceed
- "Start Microphone Test" button — enabled only when checkbox is checked

### Microphone Test Screen
- Browser `getUserMedia` permission prompt (triggered automatically)
- Live audio level visualiser (volume bar)
- Spoken prompt: *"Please say a few words to confirm your microphone is working."*
- "Everything sounds good — Start Interview" button — enabled after at least 2 seconds of detected audio above threshold
- "I can't hear myself / No sound detected" fallback link → inline troubleshooting tips

### Interview Active Screen
- Progress indicator: `Task 1 of 4`, `Task 2 of 4`, etc.
- Elapsed time counter (MM:SS)
- Sarah's current question displayed as text (mirrored from audio)
- Subtle recording indicator (red dot + "Recording")
- No "skip" or "pause" controls exposed to the candidate

### Completed Screen
- "Thank you, [Candidate Name]. Your interview is complete."
- Brief note: *"The recruiter will be in touch with next steps."*
- No score, no result, no transcript link

### Error / Blocked Screens
- `TOKEN_INVALID`: "This link is not valid. Please contact the recruiter."
- `TOKEN_EXPIRED`: "This link has expired (valid for 7 days). Please contact the recruiter."
- `SESSION_DONE`: "You have already completed this interview."
- `INTERRUPTED` / retry prompt: "Your connection was interrupted. You have one retry available." + "Resume Interview" button

---

## Token Validation Flow

On page load:

```
GET /api/sessions/{token}/status
  200 { status: "pending" | "in_progress" | "completed" | "expired" }
  404 → TOKEN_INVALID screen
```

Status mapping:

| API status | Page state shown |
|---|---|
| `pending` | CONSENT |
| `in_progress` (retry eligible) | RETRY_PROMPT |
| `in_progress` (retry used) | SESSION_DONE |
| `completed` | SESSION_DONE |
| `expired` | TOKEN_EXPIRED |

---

## Microphone Test Logic

1. Call `navigator.mediaDevices.getUserMedia({ audio: true })`.
2. Pipe the stream through a Web Audio `AnalyserNode`.
3. Sample RMS amplitude every 100 ms; consider mic "active" when RMS > 0.02 for ≥ 2 consecutive seconds.
4. If the user denies permission, show inline instructions for their browser and a "Try Again" button.
5. On success, keep the media stream open and pass it directly to the Interview Engine to avoid a second permission prompt.

---

## API Calls Made by This Module

| Action | Endpoint |
|---|---|
| Validate token | `GET /api/sessions/{token}/status` |
| Record consent | `PATCH /api/sessions/{token}/consent` |
| Signal interview start | `PATCH /api/sessions/{token}/start` |
| Signal retry | `PATCH /api/sessions/{token}/retry` |
| Signal completion | `PATCH /api/sessions/{token}/complete` |

---

## Dependencies

- `Module 03 — Interview Engine (Sarah)` (drives the live conversation)
- `Module 04 — Recording & Transcription` (starts/stops recording)
- `Module 09 — Auth / Link Management` (token validation)

---

## Out of Scope (v0)

- Video recording.
- Candidate identity verification.
- Anti-cheating overlays (tab-switch detection, etc.).
- Custom branding per company.
