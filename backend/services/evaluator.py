import json

import httpx

from backend.core.config import settings

# Kept as an injection point for tests and the optional Claude production swap.
client = None

EVALUATION_PROMPT = """You are an expert language assessor. Evaluate the following interview transcript and return a JSON object with these fields:

- overall_score (integer 0-100)
- cefr_level (one of: \"A2\", \"B1\", \"B2\", \"C1\")
- confidence (one of: \"low\", \"medium\", \"high\")
- fluency_score, vocabulary_score, grammar_score, pronunciation_score, comprehension_score (integers 0-100)
- strengths and concerns (arrays of objects with \"text\" and \"timestamp\")
- evidence (array of objects with \"timestamp\", \"quote\", \"dimension\", and \"note\")
- candidate_speaking_time and word_count (integers)

{inconclusive_note}

Transcript:
{transcript}

Respond with valid JSON only, no markdown."""


def format_transcript(transcript: list[dict]) -> str:
    lines = []
    for entry in transcript:
        role = "Sarah" if entry.get("role") == "assistant" else "Candidate"
        timestamp = float(entry.get("timestamp", 0))
        lines.append(f"[{int(timestamp) // 60:02d}:{int(timestamp) % 60:02d}] {role}: {entry.get('text', '')}")
    return "\n".join(lines)


def empty_result(error: str | None = None) -> dict:
    result = {
        "overall_score": None,
        "cefr_level": None,
        "confidence": "low",
        "fluency_score": None,
        "vocabulary_score": None,
        "grammar_score": None,
        "pronunciation_score": None,
        "comprehension_score": None,
        "strengths": [],
        "concerns": [],
        "evidence": [],
        "candidate_speaking_time": None,
        "word_count": None,
    }
    if error:
        result["error"] = error
    return result


async def evaluate(transcript: list[dict], language: str = "en", inconclusive: bool = False) -> dict:
    note = "Note: This interview was incomplete. Set inconclusive: true." if inconclusive else ""
    prompt = EVALUATION_PROMPT.format(
        inconclusive_note=note,
        transcript=format_transcript(transcript),
    )

    try:
        if client is not None:
            message = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}],
            )
            return json.loads(message.content[0].text)

        async with httpx.AsyncClient(timeout=60.0) as http_client:
            response = await http_client.post(
                f"{getattr(settings, 'ollama_base_url', 'http://localhost:11434').rstrip('/')}/api/generate",
                json={
                    "model": getattr(settings, "ollama_model", "llama3.3"),
                    "prompt": prompt,
                    "stream": False,
                    "format": "json",
                },
            )
            response.raise_for_status()
            return json.loads(response.json()["response"])
    except Exception as exc:
        return empty_result(str(exc))
