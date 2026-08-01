# Module 03 — Interview Engine (Sarah)

## Purpose

Sarah is the AI interviewer. She conducts a structured, real-time voice conversation with the candidate, following a fixed four-task script in the chosen language (English or French). She handles turn-taking, candidate interruptions, and follow-up probing within strict budget constraints.

---

## Responsibilities

- Manage the end-to-end conversation lifecycle: greet → Task 1 → Task 2 → Task 3 → Task 4 → close.
- Deliver questions and responses as natural-sounding speech.
- Detect when the candidate has finished speaking and hand the turn back to Sarah.
- Issue up to two follow-up questions per interview when an answer is too short or unclear.
- Handle candidate interruptions gracefully (barge-in).
- Signal task transitions to `Module 04 — Recording & Transcription` for timestamping.
- Surface the current question text to `Module 02 — Candidate Interview Page` for display.
- Emit structured turn events consumed by the transcript pipeline.

---

## Interview Script

All four tasks are fixed. Sarah must have English and French equivalents stored separately; the correct set is selected at session start.

### Task 1 — Introduction
> *"Could you start by telling me a bit about yourself — your current work, studies, or recent experience?"*

Goal: warm-up, establish baseline fluency and comfort.

### Task 2 — Past Experience (STAR)
> *"Can you describe a challenge you faced at work or in your studies, what you did to address it, and what the outcome was?"*

Goal: structured narrative, past tense, discourse coherence.

### Task 3 — Opinion
> *"[Topic presented]. What's your position on this, and why?"*

Topics are drawn from a small fixed pool (≥ 5 per language) and selected pseudo-randomly per session to reduce coaching. Goal: argumentation, hedging, abstract vocabulary.

### Task 4 — Reformulation
> *"I'm going to read you a short message. Afterwards, please restate the main idea in your own words."*

Sarah reads a short passage (3–5 sentences). Goal: listening comprehension, paraphrase, lexical range.

---

## Follow-up Logic

Sarah tracks a per-interview follow-up counter (max = 2, global across all tasks).

A follow-up is triggered when:
- The candidate's response is **< 30 seconds** of speaking time, OR
- The response does not address the question (detected heuristically by the LLM turn manager).

Follow-up prompts (examples):
- *"Could you tell me a bit more about that?"*
- *"Can you give me a specific example?"*
- *"What was the final outcome in that situation?"*

Once the counter reaches 2, Sarah does not probe further regardless of answer quality. She moves to the next task.

---

## Conversation Flow

```
GREETING
  │
  ▼
TASK 1 ──► [FOLLOW-UP?] ──► TASK 2 ──► [FOLLOW-UP?]
                                │
                                ▼
                          TASK 3 ──► [FOLLOW-UP?] ──► TASK 4 ──► [FOLLOW-UP?]
                                                              │
                                                              ▼
                                                          CLOSING
                                                              │
                                                              ▼
                                                      emit SESSION_COMPLETE
```

---

## Barge-in Handling

The voice provider must support interruption detection (candidate starts speaking while Sarah is still talking). On barge-in:
1. Sarah's audio output is immediately stopped.
2. The candidate's utterance is captured as normal.
3. Sarah does not re-speak the interrupted portion; she responds to what the candidate said.

If the provider does not natively support barge-in, implement a VAD (Voice Activity Detection) layer in the browser that sends a `barge_in` signal to the server, which triggers a `stop_speaking` command to the TTS stream.

---

## Voice & LLM Configuration

| Concern | Recommended starting point |
|---|---|
| Voice provider | ElevenLabs Conversational AI (credits available) |
| Fallback TTS | ElevenLabs TTS + Whisper STT (non-streaming) |
| Language model | Claude or GPT-4o (turn manager + follow-up decision) |
| Barge-in | ElevenLabs native, or browser VAD |
| STT | Provider-bundled or Whisper |

Sarah's voice must be configured separately for English and French (accent + cadence).

---

## Events Emitted

All events carry `session_id` and `timestamp_ms` (relative to interview start).

| Event | Payload |
|---|---|
| `sarah.speaking` | `{ task, text, turn_index }` |
| `sarah.listening` | `{ task, turn_index }` |
| `candidate.utterance` | `{ task, turn_index, duration_ms }` |
| `task.complete` | `{ task_number }` |
| `followup.issued` | `{ task, followup_index }` |
| `session.complete` | `{ total_duration_ms, candidate_speaking_ms }` |
| `session.error` | `{ code, message }` |

---

## Timing Constraints

| Phase | Target |
|---|---|
| Total interview duration | 10–12 minutes |
| Minimum to be scored (not Inconclusive) | ≥ 3 tasks completed |
| Sarah response latency | < 1.5 s after candidate stops |
| Maximum silence before re-prompt | 8 s (Sarah asks "Are you still there?") |
| Absolute session timeout | 20 minutes (triggers graceful close) |

---

## Inconclusive Condition

If fewer than 3 tasks are completed (due to disconnection, silence, or error), the session is flagged `INCONCLUSIVE` in the database. The Evaluation Engine receives this flag and returns an Inconclusive report instead of a scored one.

---

## Dependencies

- `Module 04 — Recording & Transcription` (audio stream, task timestamps)
- `Module 08 — Database & Storage` (session state, follow-up counter persistence)
- External voice/LLM provider (ElevenLabs, Whisper, Claude/GPT-4o)

---

## Out of Scope (v0)

- Adaptive question selection based on live scoring.
- Emotion or sentiment detection.
- Video or facial analysis.
- More than four tasks.
