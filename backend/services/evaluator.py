import json
import inspect
import re
import asyncio
import logging

import httpx

from backend.core.config import settings

logger = logging.getLogger(__name__)

# Kept as an injection point for tests and the optional Claude production swap.
client = None
gemini_client = None
if getattr(settings, "llm_provider", "ollama").lower() == "anthropic":
    try:
        from anthropic import AsyncAnthropic

        if getattr(settings, "anthropic_api_key", None):
            client = AsyncAnthropic(api_key=settings.anthropic_api_key)
    except ImportError:
        pass

DIMENSION_WEIGHTS = {
    "interaction_comprehension": 0.25,
    "fluency_coherence": 0.25,
    "grammar_language_control": 0.20,
    "vocabulary_range": 0.15,
    "pronunciation_intelligibility": 0.15,
}

DIMENSION_ALIASES = {
    "interaction_comprehension": (
        "interaction_comprehension", "interaction_comprehension_score", "interaction_and_comprehension", "comprehension",
        "comprehension_score", "task_achievement",
    ),
    "fluency_coherence": ("fluency_coherence", "fluency_coherence_score", "fluency", "fluency_score"),
    "grammar_language_control": (
        "grammar_language_control", "grammar_language_control_score", "grammar_accuracy", "grammar", "grammar_score",
    ),
    "vocabulary_range": ("vocabulary_range", "vocabulary_range_score", "vocabulary", "vocabulary_score"),
    "pronunciation_intelligibility": (
        "pronunciation_intelligibility", "pronunciation_intelligibility_score", "pronunciation", "pronunciation_score",
    ),
}


EVALUATION_PROMPT = """You are an expert language assessor. Estimate the candidate's spoken language level using a B2-style assessment. This is not an official language certification.

Evaluate the following interview transcript and return a JSON object with these fields:

- interaction_comprehension_score, fluency_coherence_score, grammar_language_control_score, vocabulary_range_score, pronunciation_intelligibility_score (integers 0-100)
- strengths and concerns (arrays of objects with \"text\" and \"timestamp\")
- evidence (array of objects with \"timestamp\", \"quote\", \"dimension\", and \"note\")
- candidate_speaking_time and word_count (integers; derive these from the candidate turns)

{inconclusive_note}

Scoring weights are fixed and must not be changed: interaction and comprehension 25%, fluency and coherence 25%, grammar and language control 20%, vocabulary and range 15%, pronunciation and intelligibility 15%. The application calculates the overall score from the five dimension scores.
Pronunciation may only be estimated from transcript markers and must be treated as less certain without direct audio analysis. Every evidence item must use a timestamp from a candidate turn and include a short direct quote.

Transcript:
{transcript}

Respond with valid JSON only, no markdown."""

EVALUATION_SCHEMA = {
    "type": "object",
    "required": [
        "interaction_comprehension_score", "fluency_coherence_score",
        "grammar_language_control_score", "vocabulary_range_score",
        "pronunciation_intelligibility_score", "strengths", "concerns",
        "evidence", "candidate_speaking_time", "word_count",
    ],
    "properties": {
        "interaction_comprehension_score": {"type": "integer", "minimum": 0, "maximum": 100},
        "fluency_coherence_score": {"type": "integer", "minimum": 0, "maximum": 100},
        "grammar_language_control_score": {"type": "integer", "minimum": 0, "maximum": 100},
        "vocabulary_range_score": {"type": "integer", "minimum": 0, "maximum": 100},
        "pronunciation_intelligibility_score": {"type": "integer", "minimum": 0, "maximum": 100},
        "strengths": {"type": "array"},
        "concerns": {"type": "array"},
        "evidence": {"type": "array"},
        "candidate_speaking_time": {"type": "integer", "minimum": 0},
        "word_count": {"type": "integer", "minimum": 0},
    },
}


def format_transcript(transcript: list[dict]) -> str:
    lines = []
    for entry in transcript:
        role = "Sarah" if entry.get("role") == "assistant" else "Candidate"
        raw_timestamp = entry.get("timestamp", 0)
        try:
            if isinstance(raw_timestamp, str) and ":" in raw_timestamp:
                minutes, seconds = raw_timestamp.split(":", 1)
                timestamp = int(minutes) * 60 + float(seconds)
            else:
                timestamp = float(raw_timestamp)
        except (TypeError, ValueError):
            timestamp = 0
        task = entry.get("task")
        task_label = f" (Task {task})" if task else ""
        lines.append(f"[{int(timestamp) // 60:02d}:{int(timestamp) % 60:02d}] {role}{task_label}: {entry.get('text', '')}")
    return "\n".join(lines)


def empty_result(error: str | None = None) -> dict:
    result = {
        "overall_score": None,
        "cefr_level": None,
        "confidence": "Low",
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
        "dimensions": {name: None for name in DIMENSION_WEIGHTS},
        "evaluation_status": "failed",
    }
    if error:
        result["error"] = error
    return result


def _is_retryable_provider_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return any(marker in message for marker in (
        "429", "quota", "rate limit", "resource exhausted", "timeout", "temporarily", "503", "unavailable",
    ))


async def _evaluate_with_gemini(prompt: str) -> dict:
    global gemini_client
    if gemini_client is None:
        from google import genai

        api_key = getattr(settings, "gemini_api_key", None)
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured")
        gemini_client = genai.Client(api_key=api_key)

    from google.genai import types

    for attempt in range(3):
        try:
            response = gemini_client.aio.models.generate_content(
                model=getattr(
                    settings, "gemini_evaluation_model",
                    getattr(settings, "gemini_model", "gemini-2.5-flash"),
                ),
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_json_schema=EVALUATION_SCHEMA,
                    max_output_tokens=4096,
                    temperature=0.2,
                ),
            )
            if inspect.isawaitable(response):
                response = await response
            text = getattr(response, "text", None)
            if not text:
                raise ValueError("Gemini returned an empty response")
            return json.loads(text.strip().removeprefix("```json").removesuffix("```").strip())
        except Exception as exc:
            if attempt == 2 or not _is_retryable_provider_error(exc):
                raise
            await asyncio.sleep(2 ** attempt)


def _validated_result(
    raw: dict,
    transcript: list[dict],
    duration_seconds: float | None,
    inconclusive: bool,
) -> dict:
    result = normalize_result(raw, transcript, duration_seconds, inconclusive)
    if result["overall_score"] is None or any(
        result["dimensions"].get(name) is None for name in DIMENSION_WEIGHTS
    ):
        raise ValueError("Evaluator response did not contain all five dimension scores")
    result["evaluation_status"] = "completed"
    return result


def _score(value) -> int | None:
    try:
        if value is None or value == "":
            return None
        return max(0, min(100, int(round(float(value)))))
    except (TypeError, ValueError):
        return None


def _metric(value) -> int | None:
    try:
        if value is None or value == "":
            return None
        return max(0, int(round(float(value))))
    except (TypeError, ValueError):
        return None


def _candidate_turns(transcript: list[dict]) -> list[dict]:
    return [turn for turn in transcript if turn.get("role") in ("user", "candidate")]


def _word_count(transcript: list[dict]) -> int:
    return sum(len(re.findall(r"\b[\w']+\b", str(turn.get("text", "")))) for turn in _candidate_turns(transcript))


def _fallback_speaking_time(transcript: list[dict], duration_seconds: float | None) -> int | None:
    words = _word_count(transcript)
    if words:
        # A conservative spoken-rate estimate is preferable to reporting no value.
        return int(round(words / 130 * 60))
    return None if duration_seconds is None else 0


def _nested_score(value):
    return value.get("score") if isinstance(value, dict) else value


def _get_dimension_score(raw: dict, dimensions: dict, name: str) -> int | None:
    for alias in DIMENSION_ALIASES[name]:
        if alias in raw:
            score = _score(raw[alias])
            if score is not None:
                return score
        if alias in dimensions:
            score = _score(_nested_score(dimensions[alias]))
            if score is not None:
                return score
    return None


def weighted_overall(scores: dict[str, int | None]) -> int | None:
    available = [(score, DIMENSION_WEIGHTS[name]) for name, score in scores.items() if score is not None]
    if not available:
        return None
    total_weight = sum(weight for _, weight in available)
    return int(round(sum(score * weight for score, weight in available) / total_weight))


def cefr_level_for_score(score: int | None) -> str | None:
    if score is None:
        return None
    if score < 50:
        return "A2"
    if score < 65:
        return "B1"
    if score < 80:
        return "B2"
    return "C1"


def confidence_for_interview(duration_seconds: float | None, candidate_turn_count: int, inconclusive: bool = False) -> str:
    if inconclusive or candidate_turn_count < 3 or duration_seconds is None or duration_seconds < 300:
        return "Low"
    return "High" if duration_seconds >= 480 else "Medium"


def normalize_result(
    raw: dict,
    transcript: list[dict],
    duration_seconds: float | None = None,
    inconclusive: bool = False,
) -> dict:
    """Normalize model output and apply the application's scoring rules."""
    raw = raw if isinstance(raw, dict) else {}
    dimensions = raw.get("dimensions") if isinstance(raw.get("dimensions"), dict) else {}
    dimension_scores = {
        name: _get_dimension_score(raw, dimensions, name)
        for name in DIMENSION_WEIGHTS
    }
    overall_score = weighted_overall(dimension_scores)
    if overall_score is None:
        overall_score = _score(raw.get("overall_score"))

    candidate_turns = _candidate_turns(transcript)
    candidate_speaking_time = _metric(raw.get("candidate_speaking_time"))
    if candidate_speaking_time is None:
        stats = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
        candidate_speaking_time = _metric(stats.get("candidate_speaking_time", stats.get("speaking_time")))
    if candidate_speaking_time is None:
        candidate_speaking_time = _fallback_speaking_time(transcript, duration_seconds)

    word_count = _metric(raw.get("word_count"))
    if word_count is None:
        stats = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
        word_count = _metric(stats.get("word_count", stats.get("candidate_word_count")))
    if word_count is None:
        word_count = _word_count(transcript)

    result = {
        "overall_score": overall_score,
        "cefr_level": cefr_level_for_score(overall_score),
        "confidence": confidence_for_interview(duration_seconds, len(candidate_turns), inconclusive)
            if duration_seconds is not None else str(raw.get("confidence", "Low")).capitalize(),
        "fluency_score": dimension_scores["fluency_coherence"],
        "vocabulary_score": dimension_scores["vocabulary_range"],
        "grammar_score": dimension_scores["grammar_language_control"],
        "pronunciation_score": dimension_scores["pronunciation_intelligibility"],
        "comprehension_score": dimension_scores["interaction_comprehension"],
        "strengths": raw.get("strengths", []) if isinstance(raw.get("strengths", []), list) else [],
        "concerns": raw.get("concerns", []) if isinstance(raw.get("concerns", []), list) else [],
        "evidence": raw.get("evidence", []) if isinstance(raw.get("evidence", []), list) else [],
        "candidate_speaking_time": candidate_speaking_time,
        "word_count": word_count,
        "dimensions": dimension_scores,
    }
    if inconclusive:
        result["confidence"] = "Low"
    return result


async def evaluate(
    transcript: list[dict],
    language: str = "en",
    inconclusive: bool = False,
    duration_seconds: float | None = None,
) -> dict:
    note = "Note: This interview was incomplete. Set inconclusive: true." if inconclusive else ""
    prompt = EVALUATION_PROMPT.format(
        inconclusive_note=note,
        transcript=f"Language: {language}\n{format_transcript(transcript)}",
    )

    try:
        provider = getattr(settings, "llm_provider", "gemini").lower()
        if provider == "anthropic":
            if client is None:
                raise RuntimeError("Anthropic evaluator is not configured")
            message = client.messages.create(
                model=getattr(settings, "anthropic_model", "claude-sonnet-4-6"),
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}],
            )
            if inspect.isawaitable(message):
                message = await message
            return _validated_result(json.loads(message.content[0].text), transcript, duration_seconds, inconclusive)

        if provider == "gemini":
            raw = await _evaluate_with_gemini(prompt)
            return _validated_result(raw, transcript, duration_seconds, inconclusive)

        if provider not in ("ollama", "local"):
            raise RuntimeError(f"Unsupported evaluator provider: {provider}")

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
            return _validated_result(json.loads(response.json()["response"]), transcript, duration_seconds, inconclusive)
    except Exception as exc:
        logger.exception("Evaluation failed (provider=%s)", getattr(settings, "llm_provider", "gemini"))
        return empty_result(str(exc))
