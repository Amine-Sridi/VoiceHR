import json
import os
import tempfile
import time
import asyncio
import inspect
import re
import logging

import httpx

from backend.core.config import settings
from backend.services.models import create_kokoro_tts, create_local_stack
from backend.services.transcriber import preload_whisper, transcribe_audio

logger = logging.getLogger(__name__)


GREETING = {
    "en": "Hello, I am Sarah. Thank you for joining this language assessment. To begin, could you tell me a little about yourself?",
    "fr": "Bonjour, je suis Sarah. Merci de participer à cette évaluation linguistique. Pour commencer, pouvez-vous me parler un peu de vous ?",
}


def personalized_greeting(language: str, candidate_name: str = "Candidate") -> str:
    """Return the same warm, named opening used by the local transport."""
    safe_name = " ".join(str(candidate_name or "Candidate").split())[:100]
    if language == "fr":
        return (
            f"Bonjour, {safe_name}. Je suis Sarah, et je vais conduire votre évaluation de français aujourd'hui. "
            "Merci d'être avec moi. Le but de cet entretien est de comprendre comment vous communiquez "
            "clairement et efficacement en français. Nous allons parcourir quelques questions tranquillement. "
            "Pour commencer, pouvez-vous me parler un peu de vous ?"
        )
    return (
        f"Hello, {safe_name}. I'm Sarah, and I'll be conducting your English language assessment today. "
        "Thank you for taking the time to speak with me. I want to understand how clearly and effectively "
        "you communicate, so we'll go through a few questions at a comfortable pace. "
        "To begin, could you tell me a little about yourself?"
    )

TASKS = {
    "en": [
        (
            "To begin, could you tell me a little about yourself?",
            "Could you tell me a bit more about your day-to-day responsibilities?",
        ),
        (
            "Can you describe a challenge you faced at work or in your studies, what actions you took, and what the result was?",
            "What specific steps did you personally take to address it?",
        ),
        (
            "Some people believe remote work is more productive than working in an office. What is your view on this, and why?",
            "Can you think of any arguments on the other side?",
        ),
        (
            "I will read you a short message. Please summarize it in your own words. The company has decided to postpone the product launch due to supply chain delays. Teams should focus on internal testing and documentation until further notice. How would you explain that to a colleague?",
            "Could you summarize the main decision and what the teams should do next?",
        ),
    ],
    "fr": [
        (
            "Pour commencer, pouvez-vous me parler un peu de vous ?",
            "Pouvez-vous me décrire un peu plus vos responsabilités au quotidien ?",
        ),
        (
            "Pouvez-vous me décrire un défi rencontré au travail ou dans vos études, les actions prises et le résultat obtenu ?",
            "Quelles mesures avez-vous personnellement prises pour y faire face ?",
        ),
        (
            "Certaines personnes pensent que le télétravail est plus productif que le travail en bureau. Quel est votre point de vue et pourquoi ?",
            "Pouvez-vous penser à des arguments en faveur de l'autre point de vue ?",
        ),
        (
            "Je vais vous lire un court message. Merci de le résumer avec vos propres mots. L'entreprise a décidé de reporter le lancement du produit en raison de retards dans la chaîne d'approvisionnement. Les équipes doivent se concentrer sur les tests internes et la documentation jusqu'à nouvel ordre. Comment l'expliqueriez-vous à un collègue ?",
            "Pouvez-vous résumer la décision principale et ce que les équipes doivent faire ensuite ?",
        ),
    ],
}

TASK_OBJECTIVES = {
    "en": (
        ("background", ("work", "study", "experience", "responsib", "role")),
        ("challenge, action, and result", ("challenge", "problem", "action", "step", "result", "learn")),
        ("opinion and counterargument", ("think", "believe", "because", "why", "other", "however")),
        ("message comprehension and reformulation", ("launch", "delay", "team", "test", "documentation", "summary")),
    ),
    "fr": (
        ("parcours", ("travail", "étude", "expérience", "responsabil", "poste")),
        ("défi, actions et résultat", ("défi", "problème", "action", "mesure", "résultat", "appris")),
        ("opinion et point de vue opposé", ("pense", "avis", "parce", "pourquoi", "autre", "cependant")),
        ("compréhension et reformulation", ("lancement", "retard", "équipe", "test", "documentation", "résum")),
    ),
}

ACKNOWLEDGEMENTS = {
    "en": (
        "Thanks, that gives me a useful picture. ",
        "That is helpful context. ",
        "I see, thank you for explaining that. ",
    ),
    "fr": (
        "Merci, cela me donne une bonne idée. ",
        "C'est un contexte très utile. ",
        "Je comprends, merci pour cette précision. ",
    ),
}

CLOSING = {
    "en": "Thank you so much for your time. The assessment is now complete. You will be contacted by the recruitment team.",
    "fr": "Merci beaucoup pour votre temps. L'évaluation est maintenant terminée. Vous serez contacté par l'équipe de recrutement.",
}

TERMINATION_MESSAGES = {
    "en": {
        "candidate_refused": "I understand. Since we cannot continue the assessment, I am ending the interview now. Thank you for your time.",
        "abusive_language": "I am ending the interview now because our conversation has not remained respectful. Thank you for your time.",
    },
    "fr": {
        "candidate_refused": "Je comprends. Comme nous ne pouvons pas poursuivre l'évaluation, je mets fin à l'entretien maintenant. Merci pour votre temps.",
        "abusive_language": "Je mets fin à l'entretien maintenant car notre conversation n'est pas restée respectueuse. Merci pour votre temps.",
    },
}

REDIRECT_MESSAGES = {
    "en": "I understand. I am here to focus on the assessment, so let us return to the question: {question}",
    "fr": "Je comprends. Je suis ici pour me concentrer sur l'évaluation, alors revenons à la question : {question}",
}

REFUSAL_MESSAGES = {
    "en": "That is okay, but I need your answer to continue the assessment. Please respond to this question: {question}",
    "fr": "D'accord, mais j'ai besoin de votre réponse pour poursuivre l'évaluation. Merci de répondre à cette question : {question}",
}

REFUSAL_PATTERNS = {
    "en": ("i don't want to answer", "i refuse", "no answer", "skip this question", "i won't answer", "not answering"),
    "fr": ("je ne veux pas répondre", "je refuse", "passer cette question", "je ne répondrai pas", "je ne réponds pas"),
}

ABUSIVE_WORDS = {
    "en": ("fuck you", "f*** you", "shut up", "idiot", "stupid", "moron", "bitch", "asshole"),
    "fr": ("ferme ta gueule", "ta gueule", "connard", "connasse", "idiot", "idiote", "imbécile"),
}

SEVERE_ABUSE_PATTERNS = {
    "en": ("kill you", "i will hurt you", "you should die", "nigger", "faggot"),
    "fr": ("je vais te tuer", "je vais vous tuer", "tu devrais mourir"),
}

_gemini_client = None

TARGET_INTERVIEW_SECONDS = 600
MAX_INTERVIEW_SECONDS = 720
EXTENSION_PROMPTS = {
    "en": [
        "Before we finish, could you expand on one example you shared and explain what you learned from it?",
        "Finally, how would you apply that experience in a new role?",
    ],
    "fr": [
        "Avant de terminer, pouvez-vous développer un exemple cité et expliquer ce que vous en avez appris ?",
        "Enfin, comment appliqueriez-vous cette expérience dans un nouveau poste ?",
    ],
}


_prepared_stacks = {}
_prepare_lock = asyncio.Lock()


def _tts_language(tts_settings, language: str) -> str:
    value = getattr(tts_settings, "language", language)
    value = getattr(value, "value", value)
    return "fr-fr" if value == "fr" else value


def _elevenlabs_voice(language: str) -> str:
    if language == "fr":
        return getattr(settings, "elevenlabs_voice_fr", "XB0fDUnXU5powFXDhCwa")
    return getattr(
        settings,
        "elevenlabs_voice_en",
        getattr(settings, "elevenlabs_voice_id", "EXAVITQu4vr4xnSDxMaL"),
    )


async def _warm_tts(tts, language: str) -> None:
    """Force the first local TTS model/phonemizer load before the interview."""
    kokoro = getattr(tts, "_kokoro", None)
    tts_settings = getattr(tts, "_settings", None)
    if kokoro is None or tts_settings is None:
        # ElevenLabs is warmed by its first request; do not spend an external
        # request just to prepare a session.
        return

    voice = getattr(tts_settings, "voice", None)
    warmup_text = "Bonjour, nous allons commencer." if language == "fr" else "Hello, we are ready to begin."
    async for _samples, _sample_rate in kokoro.create_stream(
        warmup_text,
        voice=voice,
        lang=_tts_language(tts_settings, language),
        speed=1.0,
    ):
        pass


async def announce_progress(websocket, task_number: int, completed: list[int],
                            follow_ups_used: int, phase: str = "task") -> None:
    await websocket.send_text(json.dumps({
        "type": "progress",
        "task": task_number,
        "total": len(TASKS["en"]),
        "completed": completed,
        "follow_ups_used": follow_ups_used,
        "phase": phase,
    }))


async def announce_task(websocket, task_number: int, text: str, follow_up: bool = False,
                        completed: list[int] | None = None, follow_ups_used: int = 0,
                        phase: str = "task") -> None:
    await announce_progress(websocket, task_number, completed or [], follow_ups_used, phase)
    await websocket.send_text(json.dumps({
        "type": "task",
        "task": task_number,
        "total": len(TASKS.get("en", ())),
        "text": text,
        "follow_up": follow_up,
        "phase": phase,
    }))


async def prepare_language(language: str):
    """Prepare and cache all speech resources needed by the browser flow."""
    language = language if language in ("en", "fr") else "en"
    if language in _prepared_stacks:
        return _prepared_stacks[language]

    async with _prepare_lock:
        if language in _prepared_stacks:
            return _prepared_stacks[language]
        model_stack = await asyncio.to_thread(create_local_stack, language)
        await asyncio.to_thread(preload_whisper, getattr(settings, "whisper_model", "base"))
        await _warm_tts(model_stack.tts, language)
        _prepared_stacks[language] = model_stack
        return model_stack


async def get_prepared_stack(language: str):
    return await prepare_language(language)


def clear_prepared_stacks() -> None:
    """Clear cached speech stacks for tests or an explicit model reload."""
    _prepared_stacks.clear()


async def send_sarah_greeting(websocket, tts, language: str, candidate_name: str = "Candidate") -> None:
    """Stream the first TTS response as raw PCM for the browser Web Audio API."""
    await speak_text(websocket, tts, personalized_greeting(language, candidate_name), language)


async def speak_text(websocket, tts, text: str, language: str) -> None:
    """Stream a Sarah response and announce when the candidate may speak."""
    kokoro = getattr(tts, "_kokoro", None)
    tts_settings = getattr(tts, "_settings", None)
    if kokoro is None or tts_settings is None:
        api_key = getattr(settings, "elevenlabs_api_key", None)
        if not api_key:
            await websocket.send_text(json.dumps({"type": "status", "text": text, "speaking": False}))
            return
        voice_id = _elevenlabs_voice(language)
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream",
                    params={"output_format": "pcm_24000"},
                    headers={"xi-api-key": api_key, "Content-Type": "application/json"},
                    json={
                        "text": text,
                        "model_id": getattr(settings, "elevenlabs_model", "eleven_multilingual_v2"),
                        "voice_settings": {
                            "stability": getattr(settings, "elevenlabs_stability", 0.42),
                            "similarity_boost": getattr(settings, "elevenlabs_similarity_boost", 0.78),
                            "style": getattr(settings, "elevenlabs_style", 0.20),
                            "use_speaker_boost": getattr(settings, "elevenlabs_speaker_boost", True),
                        },
                    },
                )
                response.raise_for_status()
            await websocket.send_text(json.dumps({
                "type": "audio_start",
                "format": "pcm_s16le",
                "sample_rate": 24000,
                "channels": 1,
                "text": text,
            }))
            for offset in range(0, len(response.content), 8192):
                await websocket.send_bytes(response.content[offset:offset + 8192])
            await websocket.send_text(json.dumps({"type": "audio_end", "speaking": False}))
            await websocket.send_text(json.dumps({"type": "status", "text": "Your turn", "speaking": False}))
            return
        except Exception:
            # Credits, connectivity, or provider errors fall back to local TTS.
            tts = create_kokoro_tts(language)
            kokoro = getattr(tts, "_kokoro", None)
            tts_settings = getattr(tts, "_settings", None)
            if kokoro is None or tts_settings is None:
                raise

    voice = getattr(tts_settings, "voice", None)
    tts_language = getattr(tts_settings, "language", language)
    tts_language = getattr(tts_language, "value", tts_language)
    if tts_language == "fr":
        tts_language = "fr-fr"
    await websocket.send_text(json.dumps({
        "type": "audio_start",
        "format": "pcm_s16le",
        "sample_rate": 24000,
        "channels": 1,
        "text": text,
    }))
    async for samples, sample_rate in kokoro.create_stream(
        text, voice=voice, lang=tts_language, speed=1.0
    ):
        await websocket.send_bytes((samples * 32767).astype("int16").tobytes())
        if sample_rate != 24000:
            # The current Kokoro service defaults to 24 kHz. Metadata is sent
            # by the service for future resampling support.
            await websocket.send_text(json.dumps({"type": "audio_rate", "sample_rate": sample_rate}))
    await websocket.send_text(json.dumps({"type": "audio_end", "speaking": False}))
    await websocket.send_text(json.dumps({"type": "status", "text": "Your turn", "speaking": False}))


def response_is_unclear(transcript: list[dict]) -> bool:
    text = " ".join(turn.get("text", "") for turn in transcript).strip()
    return len(text.split()) < 3


def response_covers_task(transcript: list[dict], language: str, task_number: int) -> bool:
    """Use lightweight semantic cues without making live routing provider-dependent."""
    text = " ".join(turn.get("text", "") for turn in transcript).lower()
    if len(text.split()) < 8:
        return False
    _objective, cues = TASK_OBJECTIVES[language][task_number - 1]
    return sum(cue in text for cue in cues) >= 2


def classify_candidate_text(text: str, language: str) -> dict:
    normalized = re.sub(r"\s+", " ", text.lower()).strip()
    severe = any(pattern in normalized for pattern in SEVERE_ABUSE_PATTERNS[language])
    abusive = severe or any(pattern in normalized for pattern in ABUSIVE_WORDS[language])
    refusal = any(pattern in normalized for pattern in REFUSAL_PATTERNS[language])
    return {"abusive": abusive, "severe": severe, "refusal": refusal}


def _clean_json_response(text: str) -> dict:
    cleaned = text.strip().removeprefix("```json").removesuffix("```").strip()
    result = json.loads(cleaned)
    if not isinstance(result, dict):
        raise ValueError("Gemini conversation response must be an object")
    return result


def _fallback_conversation_decision(language: str, task_number: int, question: str, candidate_turn: list[dict]) -> dict:
    text = " ".join(turn.get("text", "") for turn in candidate_turn)
    covered = response_covers_task(candidate_turn, language, task_number)
    return {
        "intent": "answer",
        "reply": "",
        "advance_task": covered or len(text.split()) >= 3,
        "terminate": False,
        "termination_reason": None,
    }


async def generate_conversation_decision(
    language: str,
    task_number: int,
    question: str,
    candidate_turn: list[dict],
    recent_transcript: list[dict],
    refusal_count: int,
    warning_count: int,
) -> dict:
    """Ask Gemini for the next conversational response after a candidate turn."""
    global _gemini_client
    api_key = getattr(settings, "gemini_api_key", None)
    if not api_key:
        return _fallback_conversation_decision(language, task_number, question, candidate_turn)

    if _gemini_client is None:
        from google import genai
        _gemini_client = genai.Client(api_key=api_key)

    transcript_text = "\n".join(
        f"{turn.get('role', 'unknown')}: {turn.get('text', '')}"
        for turn in recent_transcript[-8:]
    )
    candidate_text = " ".join(turn.get("text", "") for turn in candidate_turn)
    prompt = f"""You are Sarah, a warm but focused language interviewer.
The interview is conducted in {language}. The active task is {task_number}.
Current question: {question}
Recent conversation:
{transcript_text}
Candidate's latest response: {candidate_text}
Previous refusal count: {refusal_count}
Previous warning count: {warning_count}

Respond only with valid JSON containing exactly these fields:
intent: one of answer, tangent, refusal, abusive
reply: a concise natural response from Sarah, including the next question when redirecting
advance_task: boolean
terminate: boolean
termination_reason: null, candidate_refused, or abusive_language

Be conversational, acknowledge the candidate briefly, and redirect tangents to the current question.
Do not invent scores. Do not terminate for a simple tangent. A refusal should not advance the task.
"""
    from google.genai import types
    try:
        response = _gemini_client.aio.models.generate_content(
            model=getattr(settings, "gemini_model", "gemini-2.5-flash"),
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.3),
        )
        if inspect.isawaitable(response):
            response = await response
        raw = _clean_json_response(getattr(response, "text", ""))
        intent = raw.get("intent") if raw.get("intent") in {"answer", "tangent", "refusal", "abusive"} else "answer"
        terminate = bool(raw.get("terminate"))
        reason = raw.get("termination_reason") if raw.get("termination_reason") in {"candidate_refused", "abusive_language"} else None
        return {
            "intent": intent,
            "reply": str(raw.get("reply") or question),
            "advance_task": bool(raw.get("advance_task")) and intent == "answer" and not terminate,
            "terminate": terminate,
            "termination_reason": reason,
        }
    except Exception:
        return _fallback_conversation_decision(language, task_number, question, candidate_turn)


def conversational_prompt(language: str, task_number: int, text: str,
                          candidate_turn: list[dict], follow_up: bool = False) -> str:
    if follow_up or not candidate_turn:
        return text
    text_value = " ".join(turn.get("text", "") for turn in candidate_turn)
    ack = ACKNOWLEDGEMENTS[language][min(len(text_value.split()) // 20, 2)]
    return ack + text


async def transcribe_turn(audio: bytes, model_name: str) -> list[dict]:
    if not audio:
        return []
    with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as audio_file:
        audio_file.write(audio)
        path = audio_file.name
    try:
        return await asyncio.to_thread(transcribe_audio, path, model_name)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


async def run_sarah_pipeline(
    websocket,
    token: str,
    language: str,
    audio_path: str,
    *,
    candidate_name: str = "Candidate",
):
    """Run the local session transport.

    The model stack is initialized before accepting audio so missing model
    dependencies fail the session instead of producing an unevaluated report.
    The transport below preserves the browser protocol while Pipecat frames
    are being adopted.
    """
    if getattr(settings, "gemini_live_enabled", False) and getattr(settings, "gemini_api_key", None):
        from backend.services.gemini_live import run_gemini_live_pipeline
        return await run_gemini_live_pipeline(
            websocket,
            token,
            language,
            audio_path,
            candidate_name=candidate_name,
        )

    del token
    # Construct all documented local models at session start. The current
    # browser transport remains compatible with the existing frontend; the
    # models are ready for Pipecat frames when the transport sends them.
    model_stack = await get_prepared_stack(language)
    os.makedirs(os.path.dirname(audio_path), exist_ok=True)
    audio_chunks = []
    turn_audio = bytearray()
    capturing_turn_audio = False
    transcript = []
    started = time.monotonic()
    interview_complete = False
    ended_reason = "completed"
    opening_greeting = personalized_greeting(language, candidate_name)

    async def send_live_transcript(role: str, text: str):
        if not text:
            return
        try:
            await websocket.send_text(json.dumps({
                "type": "transcript_delta",
                "role": role,
                "text": text,
                "timestamp": 0,
            }))
            await websocket.send_text(json.dumps({
                "type": "transcript_turn_end",
                "role": role,
            }))
        except Exception:
            logger.exception("Could not send local %s transcript", role)

    async def speak_or_report_failure(text: str):
        try:
            await send_live_transcript("assistant", text)
            await speak_text(websocket, model_stack.tts, text, language)
        except Exception as exc:
            # TTS should not terminate an otherwise usable interview.
            await websocket.send_text(json.dumps({
                "type": "status",
                "text": "Your turn",
                "speaking": False,
                 "audio_error": str(exc),
             }))

    async def report_session_error(stage: str):
        logger.exception("Interview post-answer stage failed: %s", stage)
        try:
            await websocket.send_text(json.dumps({
                "type": "server_error",
                "stage": stage,
                "message": "Sarah could not process that answer. Please try again.",
            }))
        except Exception:
            logger.exception("Could not report interview error to browser: %s", stage)

    await websocket.send_text(json.dumps({"type": "ready"}))
    await announce_task(websocket, 1, opening_greeting, completed=[], follow_ups_used=0)
    await speak_or_report_failure(opening_greeting)
    task_index = 0
    follow_up_count = 0
    extension_count = 0
    waiting_for_candidate = False
    response_deadline = None
    elapsed = 0.0
    completed_tasks = []
    refusal_count = 0
    warning_count = 0

    async def complete_assessment(reason: str = "completed"):
        nonlocal interview_complete, waiting_for_candidate, ended_reason
        interview_complete = True
        ended_reason = reason
        closing = CLOSING[language] if reason == "completed" else TERMINATION_MESSAGES[language][reason]
        transcript.append({
            "role": "assistant", "text": closing,
            "timestamp": time.monotonic() - started,
            "phase": "closing" if reason == "completed" else "termination",
            "termination_reason": None if reason == "completed" else reason,
        })
        await speak_or_report_failure(closing)
        await websocket.send_text(json.dumps({
            "type": "conversation_complete" if reason == "completed" else "conversation_terminated",
            "reason": None if reason == "completed" else reason,
        }))
        waiting_for_candidate = False

    async def continue_interview(candidate_turn: list[dict]):
        nonlocal task_index, follow_up_count, extension_count, waiting_for_candidate, response_deadline
        nonlocal refusal_count, warning_count
        transcript.extend(candidate_turn)

        for turn in candidate_turn:
            turn["task"] = min(task_index + 1, len(TASKS[language]))
            turn["phase"] = "discussion"

        if candidate_turn:
            candidate_text = " ".join(turn.get("text", "") for turn in candidate_turn)
            safety = classify_candidate_text(candidate_text, language)
            if safety["severe"] or (safety["abusive"] and warning_count >= 1):
                await complete_assessment("abusive_language")
                return
            if safety["abusive"]:
                warning_count += 1
                warning = REFUSAL_MESSAGES[language].format(question=TASKS[language][min(task_index, len(TASKS[language]) - 1)][0])
                warning = warning.replace("That is okay, but", "Please keep our conversation respectful. That is okay, but") if language == "en" else warning
                await announce_task(
                    websocket, min(task_index + 1, len(TASKS[language])), warning,
                    follow_up=True, completed=completed_tasks, follow_ups_used=follow_up_count,
                    phase="redirecting",
                )
                transcript.append({"role": "assistant", "text": warning, "timestamp": time.monotonic() - started,
                                   "task": min(task_index + 1, len(TASKS[language])), "phase": "redirecting"})
                await speak_or_report_failure(warning)
                waiting_for_candidate = False
                response_deadline = None
                return
            if safety["refusal"]:
                refusal_count += 1
                if refusal_count >= 2:
                    await complete_assessment("candidate_refused")
                    return
                question = TASKS[language][task_index][0]
                redirect = REFUSAL_MESSAGES[language].format(question=question)
                await announce_task(
                    websocket, task_index + 1, redirect, follow_up=True,
                    completed=completed_tasks, follow_ups_used=follow_up_count,
                    phase="redirecting",
                )
                transcript.append({"role": "assistant", "text": redirect, "timestamp": time.monotonic() - started,
                                   "task": task_index + 1, "phase": "redirecting", "follow_up": True})
                await speak_or_report_failure(redirect)
                waiting_for_candidate = False
                response_deadline = None
                return

        if task_index >= len(TASKS[language]):
            elapsed = time.monotonic() - started
            # Keep the in-memory transport deterministic for synthetic tests;
            # real browser sessions receive extensions until the target window.
            if 1 <= elapsed < TARGET_INTERVIEW_SECONDS and extension_count < len(EXTENSION_PROMPTS[language]):
                next_text = EXTENSION_PROMPTS[language][extension_count]
                extension_count += 1
                await announce_task(
                    websocket, len(TASKS[language]), next_text, follow_up=True,
                    completed=completed_tasks, follow_ups_used=follow_up_count,
                    phase="discussion",
                )
                transcript.append({
                    "role": "assistant", "text": next_text, "timestamp": elapsed,
                    "task": len(TASKS[language]), "phase": "discussion", "follow_up": True,
                })
                await speak_or_report_failure(next_text)
                waiting_for_candidate = False
                response_deadline = None
                return
            await complete_assessment()
            return

        question = TASKS[language][task_index][0]
        decision = await generate_conversation_decision(
            language, task_index + 1, question, candidate_turn, transcript,
            refusal_count, warning_count,
        ) if candidate_turn else None
        if decision and decision["terminate"]:
            await complete_assessment(decision["termination_reason"] or "candidate_refused")
            return

        intent = decision["intent"] if decision else "answer"
        covered = decision["advance_task"] if decision else response_covers_task(candidate_turn, language, task_index + 1)
        unclear = response_is_unclear(candidate_turn)
        if decision and intent == "tangent":
            follow_up_count += 1
            redirect = decision["reply"] or REDIRECT_MESSAGES[language].format(question=question)
            await announce_task(
                websocket, task_index + 1, redirect, follow_up=True,
                completed=completed_tasks, follow_ups_used=follow_up_count,
                phase="redirecting",
            )
            transcript.append({"role": "assistant", "text": redirect, "timestamp": time.monotonic() - started,
                               "task": task_index + 1, "phase": "redirecting", "follow_up": True})
            await speak_or_report_failure(redirect)
            waiting_for_candidate = False
            response_deadline = None
            return
        needs_clarification = unclear or (
            task_index > 0
            and not covered
            and len(" ".join(turn.get("text", "") for turn in candidate_turn).split()) >= 8
        )
        if needs_clarification and follow_up_count < 2:
            follow_up_count += 1
            next_text = (decision["reply"] if decision and not unclear else TASKS[language][task_index][1])
            await websocket.send_text(json.dumps({"type": "follow_up", "task": task_index + 1}))
            await announce_task(
                websocket, task_index + 1, next_text, follow_up=True,
                completed=completed_tasks, follow_ups_used=follow_up_count,
                phase="clarifying",
            )
        else:
            if task_index + 1 not in completed_tasks:
                completed_tasks.append(task_index + 1)
            task_index += 1
            if task_index >= len(TASKS[language]):
                await continue_interview([])
                return
            next_text = TASKS[language][task_index][0]
            next_text = (decision.get("reply") or conversational_prompt(language, task_index + 1, next_text, candidate_turn)) if decision and decision["advance_task"] else conversational_prompt(language, task_index + 1, next_text, candidate_turn)
            await announce_task(
                websocket, task_index + 1, next_text,
                completed=completed_tasks, follow_ups_used=follow_up_count,
            )
        transcript.append({
            "role": "assistant", "text": next_text,
            "timestamp": time.monotonic() - started,
            "task": min(task_index + 1, len(TASKS[language])),
            "phase": "clarifying" if needs_clarification else "discussion",
            "follow_up": bool(needs_clarification),
        })
        await speak_or_report_failure(next_text)
        waiting_for_candidate = False
        response_deadline = None

    # The greeting is also the first task prompt. Its response is handled by
    # the same state machine as all later turns.
    transcript.append({"role": "assistant", "text": opening_greeting, "timestamp": 0})
    while True:
        # Recording chunks can arrive in a tight loop. Refresh the deadline
        # periodically rather than once per chunk, which keeps the transport
        # cheap while still enforcing the hard session limit.
        if not audio_chunks or len(audio_chunks) % 100 == 0:
            elapsed = time.monotonic() - started
        remaining = MAX_INTERVIEW_SECONDS - elapsed
        if remaining <= 0:
            await complete_assessment()
            continue
        response_timeout = max(0, response_deadline - time.monotonic()) if response_deadline is not None else None
        timeout = min(remaining, response_timeout) if response_timeout is not None else remaining
        try:
            message = await asyncio.wait_for(websocket.receive(), timeout=timeout)
        except asyncio.TimeoutError:
            if interview_complete:
                continue
            if time.monotonic() - started >= MAX_INTERVIEW_SECONDS:
                await complete_assessment()
                continue
            await continue_interview([])
            continue
        if interview_complete:
            # The client may still be flushing the recording and can send a
            # stale ready_for_candidate from the closing audio. Do not start
            # another task after the assessment has completed.
            if message.get("type") == "websocket.disconnect":
                break
            if message.get("bytes"):
                audio_chunks.append(message["bytes"])
            elif message.get("text"):
                try:
                    event = json.loads(message["text"])
                except json.JSONDecodeError:
                    event = {"type": message["text"]}
                if event.get("type") == "end":
                    break
            continue
        if message.get("type") == "websocket.disconnect":
            raise ConnectionError("candidate disconnected")
        if message.get("bytes"):
            if capturing_turn_audio:
                turn_audio.extend(message["bytes"])
            else:
                audio_chunks.append(message["bytes"])
        elif message.get("text"):
            try:
                event = json.loads(message["text"])
            except json.JSONDecodeError:
                event = {"type": message["text"]}
            if event.get("type") == "heartbeat":
                continue
            if event.get("type") == "speech_start":
                waiting_for_candidate = False
                response_deadline = None
            if event.get("type") == "barge_in":
                # The browser may detect speech while Sarah's audio is still
                # playing. The audio stream cannot be rewound, but the next
                # turn is still captured and evaluated normally.
                waiting_for_candidate = True
                response_deadline = time.monotonic() + 30
            if event.get("type") == "ready_for_candidate":
                waiting_for_candidate = True
                response_deadline = time.monotonic() + 30
            if event.get("type") == "turn_audio_start":
                turn_audio = bytearray()
                capturing_turn_audio = True
            if event.get("type") == "turn_audio_end":
                capturing_turn_audio = False
                audio_size = len(turn_audio)
                logger.info("Received candidate answer audio: %d bytes", audio_size)
                try:
                    candidate_turn = await transcribe_turn(
                        bytes(turn_audio), getattr(settings, "whisper_model", "base")
                    )
                    logger.info("Transcribed candidate answer: %d turns", len(candidate_turn))
                    for turn in candidate_turn:
                        turn["role"] = "user"
                        turn["timestamp"] = float(turn.get("timestamp", 0)) + (time.monotonic() - started)
                    await send_live_transcript(
                        "user", " ".join(turn.get("text", "") for turn in candidate_turn).strip()
                    )
                    await continue_interview(candidate_turn)
                    logger.info("Completed post-answer processing")
                except Exception:
                    await report_session_error("answer_processing")
                    waiting_for_candidate = True
                    response_deadline = time.monotonic() + 30
                    await websocket.send_text(json.dumps({
                        "type": "status",
                        "text": "Your answer could not be processed. Please try again.",
                        "speaking": False,
                        "audio_error": True,
                    }))
            if event.get("type") == "transcript":
                candidate_turn = [{
                    "role": event.get("role", "user"),
                    "text": event.get("text", ""),
                    "timestamp": event.get("timestamp", time.monotonic() - started),
                }]
                await continue_interview(candidate_turn)
            if event.get("type") == "end":
                break

    with open(audio_path, "wb") as audio_file:
        for chunk in audio_chunks:
            audio_file.write(chunk)
    if not any(turn.get("role") == "user" for turn in transcript) and os.path.getsize(audio_path):
        transcript.extend(transcribe_audio(audio_path, getattr(settings, "whisper_model", "base")))
    return transcript, elapsed, ended_reason
