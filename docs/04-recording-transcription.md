# Module 04 — Recording & Transcription

## Purpose

Captures the full interview audio, stores it locally, and produces a speaker-labelled transcript with word-level timestamps. This module is the source of truth for all downstream evaluation and report generation.

---

## Responsibilities

- Start and stop audio recording tied to session lifecycle events from `Module 03`.
- Merge or track both audio channels (Sarah + candidate) into a single recording.
- Run or receive transcription with diarisation (speaker labels: `SARAH` / `CANDIDATE`).
- Attach task-boundary timestamps to transcript segments.
- Persist the recording file and structured transcript to local storage.
- Update the session record in the database with file paths and duration metadata.

---

## Recording

### Audio Sources

| Source | Capture method |
|---|---|
| Candidate microphone | Browser `getUserMedia` stream passed from the mic test |
| Sarah (TTS output) | Provider audio stream or browser audio element capture |

The two streams are combined into a single stereo or dual-mono recording where possible. If the provider bundles server-side recording (e.g., ElevenLabs session recording), use that as the primary recording and supplement with the browser capture as a fallback.

### File Format

```
recordings/{session_id}.webm   (preferred — browser-native)
recordings/{session_id}.mp3    (converted server-side for compatibility)
```

Both formats are stored. The `.mp3` is used for the report player; the `.webm` is the raw archive.

### Recording Trigger

```
Session event: sarah.speaking (task=1, turn_index=0)  →  START recording
Session event: session.complete                        →  STOP recording, flush to disk
Session event: session.error                           →  STOP recording, mark partial
```

Recording is never started during the consent or mic test phases.

---

## Transcription

### Output Structure

The transcript is stored as a JSON array of segments:

```json
[
  {
    "speaker": "SARAH",
    "task": 1,
    "start_ms": 0,
    "end_ms": 8200,
    "text": "Could you start by telling me a bit about yourself?"
  },
  {
    "speaker": "CANDIDATE",
    "task": 1,
    "start_ms": 9100,
    "end_ms": 94300,
    "text": "Sure, so I currently work as a product manager at..."
  }
]
```

Fields:

| Field | Type | Notes |
|---|---|---|
| `speaker` | `"SARAH"` \| `"CANDIDATE"` | Required; no unnamed speakers |
| `task` | integer 1–4 | Injected from Interview Engine task events |
| `start_ms` | integer | Milliseconds from interview start |
| `end_ms` | integer | Milliseconds from interview start |
| `text` | string | Raw transcribed text, no normalisation applied |

### Transcription Source

Preference order:

1. **Provider-bundled diarised transcript** — if the voice provider returns a timestamped, speaker-labelled transcript natively (ElevenLabs, AssemblyAI, Deepgram), use it directly, map speaker IDs to `SARAH`/`CANDIDATE`.
2. **Whisper + pyannote.audio** — run Whisper for transcription, pyannote for diarisation, align and merge.
3. **Whisper alone** — Sarah's turns are reconstructed from the Interview Engine script (known text + timestamps), so only the candidate's audio needs to be transcribed.

Option 3 is the fallback that always works regardless of provider.

### Speaker Attribution Without Diarisation

Because Sarah's script is deterministic and her turn start/end times are emitted as events, her transcript can be reconstructed without audio analysis:

```
sarah.speaking event → { text, start_ms, end_ms } → inject as SARAH segment
candidate.utterance events → audio slice → transcribe → inject as CANDIDATE segment
```

This approach ensures a complete, correctly attributed transcript even when diarisation is unavailable.

---

## Computed Metadata

After transcription is complete, derive and store:

| Metric | Derivation |
|---|---|
| `interview_duration_ms` | `session.complete.total_duration_ms` |
| `candidate_speaking_ms` | Sum of all `CANDIDATE` segment durations |
| `candidate_word_count` | Word count of all `CANDIDATE` segments |
| `sarah_speaking_ms` | Sum of all `SARAH` segment durations |

---

## Storage Layout

```
/data/
  recordings/
    {session_id}.webm
    {session_id}.mp3
  transcripts/
    {session_id}.json
```

Paths are stored in the `sessions` database table after writing:

```sql
UPDATE sessions SET
  recording_path   = 'recordings/{session_id}.mp3',
  transcript_path  = 'transcripts/{session_id}.json',
  duration_ms      = ?,
  candidate_ms     = ?,
  word_count       = ?
WHERE session_id = ?;
```

---

## Error Handling

| Failure | Behaviour |
|---|---|
| Browser mic stream lost mid-interview | Emit `session.error`, mark session `INTERRUPTED`, preserve partial recording |
| Transcription API timeout | Retry once after 30 s; if still failing, store raw audio only and flag `transcript_pending` |
| Disk write failure | Log error, attempt write to `/tmp` fallback, alert in server log |
| Recording < 60 s of audio | Flag session as `INCONCLUSIVE` (passed to Evaluation Engine) |

---

## Dependencies

- `Module 03 — Interview Engine (Sarah)` (task events, turn events, session lifecycle)
- `Module 08 — Database & Storage` (session record updates)
- External: voice provider recording API, Whisper (optional), pyannote.audio (optional)

---

## Out of Scope (v0)

- Video recording.
- Real-time transcription display to the candidate.
- Cloud storage upload.
- Long-term retention policy / automatic deletion.
