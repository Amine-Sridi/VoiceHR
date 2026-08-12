# Edge Cases

All known failure states, what triggers them, how the system handles them, and what the admin sees.

---

## Token Errors

### Invalid token
**Trigger:** candidate opens a link with a UUID that doesn't exist in the DB (mistyped, truncated, fabricated).
**HTTP response:** `404`
**Candidate sees:** "This link is invalid. Please contact the recruitment team."
**Admin action:** none needed.

### Expired token
**Trigger:** `expires_at` has passed (7 days after invite creation).
**HTTP response:** `410 Gone`
**Candidate sees:** "This interview link has expired. Please contact the recruitment team."
**Admin action:** generate a new invite link from `/admin`.

### Already-used token
**Trigger:** candidate (or a bot) hits the link after `status` is `active`, `completed`, `inconclusive`, or `error`.
**HTTP response:** `409 Conflict`
**Candidate sees:** "This interview has already been completed. If you believe this is an error, please contact the recruitment team."
**Admin action:** none. Check `/admin/reports` if they believe the interview never ran.

---

## Microphone Errors

### Permission denied
**Trigger:** candidate clicks "Allow mic" then denies, or browser blocks mic access.
**Candidate sees:** "Microphone access was denied. Please allow microphone access in your browser settings and reload the page." with a step-by-step screenshot guide.
**System state:** interview stays `pending` — WebSocket was never opened.

### No microphone detected
**Trigger:** `getUserMedia` throws `NotFoundError`.
**Candidate sees:** "No microphone was detected. Please connect a microphone and reload the page."

### Mic silently fails mid-interview
**Trigger:** `MediaRecorder` stops emitting data while WebSocket is open.
**Detection:** Pipecat's VAD (Silero) detects >30 seconds of silence.
**Sarah's behaviour:** "I'm having trouble hearing you — could you check your microphone and let me know when you're ready?"
**If silence continues 60s:** pipeline closes, triggers retry flow.

---

## WebSocket / Connection Errors

### WebSocket drops before interview starts
**Trigger:** network blip between `/start` call and first audio frame.
**System state:** `status = active` was already set. Token cannot be reused as `pending`.
**Fix:** backend resets `status = pending` if no audio is received within 30 seconds of `started_at`.

```python
# Scheduled cleanup (run on startup, check every 5 min)
def reset_stale_active_interviews(db):
    db.execute("""
        UPDATE interviews
        SET status = 'pending'
        WHERE status = 'active'
          AND started_at < datetime('now', '-30 seconds')
          AND retry_count = 0
    """)
    db.commit()
```

### WebSocket drops mid-interview (first drop)
**Trigger:** network interruption after at least one user turn.
**`ws.onclose` on frontend:** `retryCount < 1` → show retry screen.
**Candidate sees:** "Your connection was interrupted. Click below to reconnect and continue."
**On reconnect:** frontend calls `POST /api/interview/{token}/start` again → backend checks `retry_count`, resets pipeline.
**Server:** increments `retry_count` to 1, resets `status = pending`, re-opens pipeline.

### WebSocket drops mid-interview (second drop)
**Trigger:** second network failure in the same interview.
**Frontend:** `retryCount == 1` → show permanent error screen.
**Candidate sees:** "Your connection was lost again. Please contact the recruitment team."
**Server:** sets `status = error`, saves whatever partial transcript was accumulated.
**Admin:** receives no report. Sees `status = error` in `/admin/reports`. Partial transcript is saved if > 0 turns.

---

## Pipecat / Pipeline Errors

### Ollama not running
**Trigger:** `POST http://localhost:11434/api/generate` returns `ConnectionRefusedError`.
**Detection:** caught in `agent.py` when pipeline starts.
**Candidate sees:** "The interview service is temporarily unavailable. Please try again in a few minutes."
**Status:** reset to `pending`.
**Admin sees:** server logs show `[ERROR] Ollama connection refused`.
**Fix:** `ollama serve` or `ollama pull llama3.3` if model is missing.

### LLM response timeout
**Trigger:** Ollama takes >30 seconds to generate a response (overloaded CPU/RAM).
**Pipecat behaviour:** pipeline emits a timeout event.
**Sarah's behaviour:** falls back to a filler phrase: "Just a moment..." — then retries once.
**If second timeout:** pipeline closes gracefully. Transcript up to that point is saved and evaluated.

### faster-whisper fails to transcribe
**Trigger:** audio chunk is corrupted or too short.
**Pipecat behaviour:** STT returns empty string — LLM context receives no new user turn.
**Sarah's behaviour:** after 8s silence, uses the built-in prompt: "Could you repeat that? I didn't quite catch it."
**No action needed** unless it happens repeatedly (check audio encoding in `MediaRecorder`).

---

## Evaluator Errors

### Ollama returns malformed JSON
**Trigger:** LLM response is not valid JSON (e.g. includes prose preamble despite `format: json`).
**Detection:** `json.loads()` raises `JSONDecodeError` in `parse_scores()`.
**Handling:**
```python
try:
    return json.loads(clean)
except json.JSONDecodeError:
    # Save raw transcript, mark report as needing manual review
    db.execute("UPDATE interviews SET status = 'error' WHERE id = ?", (interview_id,))
    save_raw_transcript(interview_id, transcript)
    return None
```
**Admin sees:** `/admin/reports` shows status `error` with a "Manual review needed" badge. Raw transcript is accessible.

### Evaluator timeout (>120s)
**Trigger:** Ollama takes too long on a long transcript.
**Handling:** `httpx.AsyncClient(timeout=120.0)` raises `TimeoutException`. Same fallback as malformed JSON — save raw transcript, mark `error`.

### Missing required fields in LLM response
**Trigger:** model returns JSON but omits `cefr_level` or `overall_score`.
**Handling:** validate response schema before saving:
```python
required = {"overall_score", "cefr_level", "confidence", "inconclusive", "dimensions"}
if not required.issubset(result.keys()):
    raise ValueError(f"Evaluator response missing fields: {required - result.keys()}")
```
Falls back to `error` status + raw transcript save.

---

## Inconclusive Interviews

**Triggers (either condition):**
- `duration_seconds < 300` (under 5 minutes)
- Fewer than 3 user turns in transcript

**Behaviour:**
- Evaluator is still called — it receives the partial transcript
- Prompt includes: `"Note: This interview was incomplete. Set inconclusive: true."`
- `status` set to `inconclusive` in `interviews` table
- Report is created and saved normally
- Report page shows a yellow "Inconclusive" banner
- Score bars are hidden; raw dimension comments are shown
- Admin email (if enabled) states: "Interview inconclusive — insufficient data for reliable scoring."

---

## Email Errors (Optional Feature)

### Resend API key not set
**Behaviour:** `mailer.py` detects `settings.resend_api_key is None` → skips silently, logs a warning.
**Admin:** visits `http://localhost:8000/admin/reports` to find the report link manually.

### Resend API call fails (rate limit, network)
**Behaviour:** caught exception, logged. Report is still saved to DB.
**Admin:** same fallback — `/admin/reports` always works regardless of email status.

---

## Audio Storage Errors

### Disk full
**Trigger:** `aiofiles.open(audio_path, 'wb')` raises `OSError`.
**Handling:** log error, set `audio_path = None` in recordings table.
**Report:** renders without audio player (player div hidden if `audio_path` is null).

### Audio file missing at report time
**Trigger:** file was saved but later deleted manually.
**Handling:** `GET /recordings/{filename}` returns `404`. Frontend hides player gracefully.

---

## Summary Table

| Scenario | Status After | Report Created | Admin Notified |
|---|---|---|---|
| Normal completion | `completed` | ✅ Yes | ✅ (if email set) |
| Inconclusive (short) | `inconclusive` | ✅ Yes (flagged) | ✅ (if email set) |
| First disconnect | `pending` (reset) | ❌ No | ❌ |
| Second disconnect | `error` | ❌ No (raw transcript saved) | ❌ |
| Ollama down | `pending` (reset) | ❌ No | ❌ |
| Evaluator bad JSON | `error` | ❌ No (raw transcript saved) | ❌ |
| Stale active (30s) | `pending` (auto-reset) | ❌ No | ❌ |
| Expired token | unchanged | — | — |
| Invalid token | unchanged | — | — |
