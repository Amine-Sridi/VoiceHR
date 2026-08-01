# Module 06 — Detailed Report Page

## Purpose

A read-only, recruiter-facing page that presents the full evaluation output for a single interview session. Accessed via the report link included in the admin notification email. Not visible to the candidate.

---

## Responsibilities

- Authenticate the report link (token-gated, no login required).
- Fetch and render the structured report from `Module 05 — Evaluation Engine`.
- Serve the interview recording as a seekable audio player.
- Display the full speaker-labelled transcript, with clickable timestamps that seek the player.
- Present all five dimension scores, evidence, strengths, and concerns.
- Show session metadata: duration, candidate speaking time, word count.

---

## Access Control

The report URL embeds a signed `report_token` distinct from the interview token:

```
http://localhost:PORT/report/{report_token}
```

- Token is single-use only for the first load, then switches to a persistent session cookie for subsequent visits.
- No expiry on report tokens in v0 (they remain accessible indefinitely).
- A 404 is returned for unknown tokens; no hint about whether the session exists.

---

## Page Layout

```
┌─────────────────────────────────────────────────┐
│  VoiceHR — Interview Report                     │
│  Candidate: Jane Doe   Language: English        │
│  Interview Date: 2026-08-01   Duration: 11:23   │
├─────────────────────────────────────────────────┤
│  OVERALL RESULT    │  CONFIDENCE                │
│  B2                │  High                      │
│  Overall Score: 74 │                            │
├─────────────────────────────────────────────────┤
│  DIMENSION SCORES                               │
│  ░░░░░░░░░░ Interaction & Comprehension  78/100 │
│  ░░░░░░░░░░ Fluency & Coherence          72/100 │
│  ░░░░░░░░░░ Grammar & Language Control   68/100 │
│  ░░░░░░░░░░ Vocabulary & Range           80/100 │
│  ░░░░░░░░░░ Pronunciation & Intelligib.  75/100 │
├─────────────────────────────────────────────────┤
│  STRENGTHS                │  CONCERNS           │
│  • ...                    │  • ...              │
├─────────────────────────────────────────────────┤
│  EVIDENCE (timestamped)                         │
│  [00:02:14] "I was responsable..." ← seek       │
│  [00:07:40] "The outcome was..."   ← seek       │
├─────────────────────────────────────────────────┤
│  RECORDING                                      │
│  ▶ ──────────────────────────── 11:23           │
├─────────────────────────────────────────────────┤
│  TRANSCRIPT                                     │
│  [00:00:00] SARAH: Could you start by...        │
│  [00:00:09] CANDIDATE: Sure, so I currently...  │
│  ...                                            │
└─────────────────────────────────────────────────┘
```

---

## UI Components

### Header / Summary Card
- Candidate name, assessment language
- Interview date and total duration (MM:SS)
- Overall result label (e.g., "B2"), overall score (0–100), confidence badge

### Dimension Scores Panel
Five rows, one per dimension. Each row shows:
- Dimension name
- Horizontal score bar (visual weight proportional to 0–100)
- Numeric score (e.g., `78 / 100`)
- Expandable section: strengths bullets, concerns bullets, evidence list

### Evidence Section
All timestamped evidence items across all dimensions, sorted chronologically:
- Timestamp displayed as `[MM:SS]` — clicking seeks the audio player to that position
- Verbatim quote from the transcript (candidate speech only)
- Evaluator note explaining the observation

### Recording Player
- Standard HTML5 `<audio>` player pointing to the locally served `.mp3`
- Current time is exposed via the player API so timestamp clicks can seek it
- Player is sticky at the bottom of the viewport on scroll (optional, recommended)

### Transcript Panel
- Full chronological transcript rendered as a scrollable list
- Each segment: `[MM:SS] SPEAKER_LABEL: text`
- Clicking `[MM:SS]` seeks the recording player
- Active segment highlighted as the audio plays (optional)

### Metadata Footer
| Field | Value |
|---|---|
| Interview Duration | Total session time (MM:SS) |
| Candidate Speaking Time | Candidate-only audio duration (MM:SS) |
| Word Count | Total candidate words |
| Tasks Completed | e.g., `4 / 4` |

---

## API Calls

| Action | Endpoint |
|---|---|
| Load report | `GET /api/reports/{report_token}` |
| Stream recording | `GET /api/recordings/{session_id}.mp3` (range-request capable) |

`GET /api/reports/{report_token}` response shape mirrors the report JSON from `Module 05`, plus session metadata and the candidate name.

---

## Inconclusive Display

When `result === "Inconclusive"`:
- Overall result badge shows "Inconclusive" in a neutral colour.
- Dimension scores panel is hidden.
- A banner explains why: *"This interview did not provide sufficient data for a reliable assessment. Reason: [inconclusive_reason]."*
- The recording and transcript panels are still shown (partial data available).

---

## Dependencies

- `Module 05 — Evaluation Engine` (report JSON)
- `Module 04 — Recording & Transcription` (audio file, transcript JSON)
- `Module 08 — Database & Storage` (session and report lookups)
- `Module 09 — Auth / Link Management` (report token validation)

---

## Out of Scope (v0)

- Candidate-facing results view.
- PDF export of the report.
- Annotation or commenting by the recruiter.
- Sharing the report with a third party.
- Analytics across multiple candidates.
