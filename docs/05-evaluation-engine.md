# Module 05 — Evaluation Engine

## Purpose

A separate, asynchronous process that runs after the interview is complete. It reads the transcript and recording metadata, scores the candidate across five language dimensions, and produces a structured JSON report consumed by the Report module and the Notification service.

---

## Responsibilities

- Be triggered by a `session.complete` event (or a polling check on the database).
- Read the session transcript, metadata, and audio from local storage.
- Score each of the five assessment dimensions independently.
- Compute an overall weighted score and map it to a CEFR-adjacent result level.
- Produce timestamped evidence for each dimension.
- Assign a confidence level to the overall result.
- Flag the report `INCONCLUSIVE` when the session did not meet minimum data thresholds.
- Write the completed report to the database.
- Trigger `Module 07 — Notification Service` on completion.

---

## Assessment Dimensions

| # | Dimension | Weight |
|---|---|---|
| 1 | Interaction and comprehension | 25% |
| 2 | Fluency and coherence | 25% |
| 3 | Grammar and language control | 20% |
| 4 | Vocabulary and range | 15% |
| 5 | Pronunciation and intelligibility | 15% |

Each dimension is scored 0–100. The overall score is a weighted average:

```
overall = (D1 × 0.25) + (D2 × 0.25) + (D3 × 0.20) + (D4 × 0.15) + (D5 × 0.15)
```

---

## Score-to-Result Mapping

| Overall Score | Result Label |
|---|---|
| ≥ 80 | Strong B2 |
| 65–79 | B2 |
| 50–64 | B1–B2 |
| < 50 | Below B2 |
| N/A | Inconclusive |

> VoiceHR provides a B2-style estimate. It is not an official language certification.

---

## Confidence Levels

| Condition | Confidence |
|---|---|
| All 4 tasks completed, ≥ 8 min candidate speech | High |
| 3–4 tasks, 5–8 min candidate speech | Medium |
| < 3 tasks OR < 5 min candidate speech | Low (or Inconclusive if < 3 tasks) |

---

## Inconclusive Condition

A session is `INCONCLUSIVE` when:
- Fewer than 3 tasks were completed, OR
- Total candidate speaking time is < 3 minutes, OR
- The transcript is missing or empty.

For inconclusive sessions, the engine skips dimension scoring and writes a minimal report with `result: "Inconclusive"` and a reason string.

---

## Scoring Approach

Each dimension is evaluated by a separate LLM prompt call, operating on the candidate-only transcript segments filtered by task.

### Prompt Design (per dimension)

```
System: You are a professional language assessor evaluating spoken English/French.
        Score only the CANDIDATE turns provided. Do not consider interviewer prompts.
        Output must be valid JSON only — no prose.

User:   Dimension: {dimension_name}
        Scoring rubric: {rubric_text}
        Language: {en|fr}
        Candidate transcript:
        {candidate_segments_json}

        Return:
        {
          "score": <0-100 integer>,
          "evidence": [
            { "timestamp_ms": <int>, "quote": "<verbatim excerpt>", "note": "<observation>" }
          ],
          "strengths": ["..."],
          "concerns": ["..."]
        }
```

Rubrics are stored as static text files per dimension and language:

```
/config/rubrics/
  en/
    01-interaction.txt
    02-fluency.txt
    03-grammar.txt
    04-vocabulary.txt
    05-pronunciation.txt
  fr/
    01-interaction.txt
    ...
```

### Pronunciation Dimension

Pronunciation cannot be evaluated from text alone. Two approaches:

1. **Provider acoustic scores** — if the voice provider returns per-utterance pronunciation scores (e.g., ElevenLabs speech analytics), use those directly to inform dimension 5.
2. **Proxy heuristics from transcript** — use disfluency markers (filled pauses `"uh"`, `"um"`, repetitions), speech rate (words/min), and reported intelligibility errors as proxies.

The evaluator prompt is adjusted accordingly: when audio-derived signals are present, they are included in the input; otherwise the model is instructed to note that pronunciation assessment is based on transcription proxies.

---

## Evidence Format

Each dimension produces 1–5 timestamped evidence items. Evidence items link back to specific moments in the recording that the report viewer can seek to.

```json
{
  "timestamp_ms": 134500,
  "quote": "I was responsable of the team, we had to made a decision...",
  "note": "Subject-verb agreement error ('had to made'); preposition error ('responsable')."
}
```

---

## Report JSON Structure

Written to `reports/{session_id}.json` and referenced in the database.

```json
{
  "session_id": "uuid",
  "generated_at": "ISO-8601",
  "result": "B2" | "Strong B2" | "B1-B2" | "Below B2" | "Inconclusive",
  "overall_score": 72,
  "confidence": "High" | "Medium" | "Low",
  "inconclusive_reason": null,
  "dimensions": [
    {
      "name": "Interaction and comprehension",
      "weight": 0.25,
      "score": 78,
      "strengths": ["..."],
      "concerns": ["..."],
      "evidence": [ { "timestamp_ms": 12400, "quote": "...", "note": "..." } ]
    }
  ],
  "metadata": {
    "language": "en",
    "interview_duration_ms": 680000,
    "candidate_speaking_ms": 420000,
    "candidate_word_count": 1240,
    "tasks_completed": 4
  }
}
```

---

## Execution & Timing

- The engine runs as a background job triggered immediately after `session.complete`.
- Target: report ready within **3 minutes** of interview end.
- Implemented as an async Node.js worker or a Python subprocess, depending on stack choice.
- LLM calls for all 5 dimensions can be made in parallel (Promise.all / asyncio.gather).
- On timeout or LLM error: retry each dimension once; if still failing, mark that dimension `null` and continue.

---

## Dependencies

- `Module 04 — Recording & Transcription` (transcript JSON, metadata)
- `Module 08 — Database & Storage` (read session, write report)
- `Module 07 — Notification Service` (trigger after report is written)
- External LLM API (Claude, GPT-4o, or equivalent)

---

## Out of Scope (v0)

- Official CEFR certification or standardised testing compliance.
- Human-in-the-loop review workflow.
- Model fine-tuning or custom classifiers.
- Multi-rater agreement calculation.
- Per-company scoring calibration.
