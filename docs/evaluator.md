# Evaluator

The evaluator sends a completed interview transcript to the configured Gemini or Ollama provider and receives structured CEFR scores. The application applies the final weights and CEFR mapping locally.

---

## CEFR Scoring Model

### 5 Dimensions

| Dimension | Weight | What It Measures |
|---|---|---|
| Interaction and comprehension | 25% | Understanding questions and responding appropriately |
| Fluency and coherence | 25% | Flow, hesitation, self-correction, logical structure |
| Grammar and language control | 20% | Sentence complexity, tense control, error frequency |
| Vocabulary and range | 15% | Lexical diversity, precision, idiomatic use |
| Pronunciation and intelligibility | 15% | Clarity, stress, and intonation from available speech evidence |

### Score → CEFR Mapping

| Overall Score | CEFR Level | Interpretation |
|---|---|---|
| 0 – 49 | A2 | Basic user — limited spontaneous production |
| 50 – 64 | B1 | Independent user — handles familiar topics |
| 65 – 79 | B2 | Upper independent — clear, detailed speech |
| 80 – 100 | C1 | Proficient user — fluent, flexible, precise |

### Confidence Levels

| Condition | Confidence |
|---|---|
| At least 3 candidate turns, duration ≥ 8 min | High |
| At least 3 candidate turns, duration 5–8 min | Medium |
| Fewer than 3 candidate turns or duration < 5 min | Low → mark Inconclusive |

---

## services/evaluator.py

```python
import httpx
import json
from backend.core.config import settings

OLLAMA_URL = f"{settings.ollama_base_url}/api/generate"

async def evaluate(transcript: list[dict], language: str, duration_seconds: int) -> dict:
    """
    Evaluate a transcript and return structured scores.
    Interface is identical whether using Ollama or Claude — only this function body changes.
    """
    prompt = build_eval_prompt(transcript, language, duration_seconds)

    async with httpx.AsyncClient(timeout=120.0) as client:
        res = await client.post(OLLAMA_URL, json={
            "model": settings.ollama_model,
            "prompt": prompt,
            "stream": False,
            "format": "json"    # Ollama structured JSON output
        })
        res.raise_for_status()

    raw = res.json()["response"]

    # Strip any accidental markdown fences
    clean = raw.strip().removeprefix("```json").removesuffix("```").strip()
    return json.loads(clean)


def build_eval_prompt(transcript: list[dict], language: str, duration_seconds: int) -> str:
    formatted = "\n".join(
        f"[{turn['timestamp']:.0f}s] {'Sarah' if turn['role'] == 'assistant' else 'Candidate'}: {turn['text']}"
        for turn in transcript
    )

    inconclusive_note = ""
    if duration_seconds < 300 or sum(1 for t in transcript if t["role"] == "user") < 3:
        inconclusive_note = '\nNote: This interview was incomplete. Set "inconclusive": true in your response.\n'

    return f"""You are an expert language assessor specialising in {language.upper()} oral proficiency evaluation using the CEFR framework.

Evaluate the following interview transcript and return a JSON object only — no preamble, no markdown, no explanation.
{inconclusive_note}
TRANSCRIPT (duration: {duration_seconds // 60}m {duration_seconds % 60}s):
{formatted}

Return exactly this JSON structure:
{{
  "overall_score": <integer 0-100>,
  "cefr_level": <"A2"|"B1"|"B2"|"C1">,
  "confidence": <"Low"|"Medium"|"High">,
  "inconclusive": <true|false>,
  "dimensions": {{
    "interaction_comprehension": {{ "score": <0-100>, "comment": "<one sentence>" }},
    "fluency_coherence": {{ "score": <0-100>, "comment": "<one sentence>" }},
    "grammar_language_control": {{ "score": <0-100>, "comment": "<one sentence>" }},
    "vocabulary_range": {{ "score": <0-100>, "comment": "<one sentence>" }},
    "pronunciation_intelligibility": {{ "score": <0-100>, "comment": "<one sentence>" }}
  }},
  "strengths": [
    {{ "timestamp": "<MM:SS>", "quote": "<candidate quote>", "note": "<assessor note>" }}
  ],
  "concerns": [
    {{ "timestamp": "<MM:SS>", "quote": "<candidate quote>", "note": "<assessor note>" }}
  ],
  "stats": {{
    "duration_seconds": {duration_seconds},
    "candidate_word_count": <integer>,
    "candidate_speaking_ratio": <float 0-1>
  }}
}}

Scoring rules:
- overall_score = (interaction_comprehension * 0.25) + (fluency_coherence * 0.25) + (grammar_language_control * 0.20) + (vocabulary_range * 0.15) + (pronunciation_intelligibility * 0.15)
- strengths: 2–4 items with specific timestamps and direct quotes
- concerns: 0–3 items (empty array if none)
- pronunciation score must be estimated from available speech evidence and treated as less certain when only a transcript is available
- If inconclusive is true, still provide dimension scores but set confidence to "Low"
"""


def parse_scores(raw: str) -> dict:
    """Fallback parser if format=json is not supported."""
    clean = raw.strip().removeprefix("```json").removesuffix("```").strip()
    return json.loads(clean)
```

---

## Expected Output Example

```json
{
  "overall_score": 72,
  "cefr_level": "B2",
  "confidence": "High",
  "inconclusive": false,
  "dimensions": {
    "interaction_comprehension": { "score": 80, "comment": "Responds appropriately and captures the main points." },
    "fluency_coherence": { "score": 75, "comment": "Speaks with good flow and clear organisation." },
    "grammar_language_control": { "score": 68, "comment": "Minor errors in complex structures but generally accurate." },
    "vocabulary_range": { "score": 78, "comment": "Strong lexical variety and precise word choice." },
    "pronunciation_intelligibility": { "score": 70, "comment": "Generally clear and intelligible." }
  },
  "strengths": [
    { "timestamp": "02:14", "quote": "I managed the project single-handedly during the transition", "note": "Strong idiomatic use and confident delivery." },
    { "timestamp": "07:42", "quote": "On the other hand, I can see why some prefer the office environment", "note": "Demonstrates balanced argumentation." }
  ],
  "concerns": [
    { "timestamp": "04:55", "quote": "If I would have known earlier I can prepare better", "note": "Conditional tense error — 'would have known' / 'could have prepared'." }
  ],
  "stats": {
    "duration_seconds": 648,
    "candidate_word_count": 1243,
    "candidate_speaking_ratio": 0.71
  }
}
```

---

## Saving the Report

After `evaluate()` returns, `process_interview()` saves the result to SQLite:

```python
report_token = generate_report_token()

db.execute("""
    INSERT INTO reports
        (interview_id, report_token, overall_score, cefr_level, confidence,
         inconclusive, dimensions_json, strengths_json, concerns_json, stats_json)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
""", (
    interview_id,
    report_token,
    result["overall_score"],
    result["cefr_level"],
    result["confidence"],
    1 if result["inconclusive"] else 0,
    json.dumps(result["dimensions"]),
    json.dumps(result["strengths"]),
    json.dumps(result["concerns"]),
    json.dumps(result["stats"]),
))
db.commit()
```

---

## Switching to Claude (Production)

Replace only the body of `evaluate()` in `evaluator.py`. Everything else — the prompt, the output schema, the save logic — stays identical.

```python
import anthropic

async def evaluate(transcript: list[dict], language: str, duration_seconds: int) -> dict:
    client = anthropic.AsyncAnthropic()   # reads ANTHROPIC_API_KEY from env
    prompt = build_eval_prompt(transcript, language, duration_seconds)

    msg = await client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}]
    )
    return parse_scores(msg.content[0].text)
```

---

## Testing the Evaluator in Isolation

```bash
python - << 'PYEOF'
import asyncio, json
from backend.services.evaluator import evaluate

# Minimal fixture transcript
transcript = [
    {"role": "assistant", "text": "Tell me about yourself.", "timestamp": 3.0},
    {"role": "user",      "text": "I work as a project manager at a software company. I handle cross-functional teams.", "timestamp": 7.5},
    {"role": "assistant", "text": "Can you describe a challenge you faced?", "timestamp": 45.0},
    {"role": "user",      "text": "Last year we had a major delivery delay. I coordinated with three departments to reorganise the timeline.", "timestamp": 50.0},
    {"role": "assistant", "text": "What is your view on remote work?", "timestamp": 120.0},
    {"role": "user",      "text": "I think it improves focus but can reduce collaboration. Both have trade-offs depending on the role.", "timestamp": 126.0},
]

result = asyncio.run(evaluate(transcript, "en", 360))
print(json.dumps(result, indent=2))
PYEOF
```

Expected: valid JSON with all required fields, `cefr_level` in `["A2","B1","B2","C1"]`, `overall_score` between 0 and 100.
