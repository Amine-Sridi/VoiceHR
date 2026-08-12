"""Factories for the speech models used by the local Pipecat stack.

Imports are intentionally lazy: the HTTP API and its tests must still start
when optional audio dependencies have not been installed yet.
"""

from dataclasses import dataclass

from backend.core.config import ELEVENLABS_VOICES, settings


class ModelIntegrationError(RuntimeError):
    """Raised when the configured local model package is unavailable."""


@dataclass(frozen=True)
class LocalModelStack:
    stt: object
    llm: object
    tts: object


def create_stt(language: str = "en"):
    try:
        from pipecat.services.whisper.stt import WhisperSTTService
    except ImportError as exc:
        raise ModelIntegrationError(
            "Install pipecat-ai[whisper] to use the local Whisper model"
        ) from exc

    # Pipecat 1.7 uses the nested module; older releases exposed the class at
    # pipecat.services.whisper. Supporting both keeps the documented setup usable.
    return WhisperSTTService(
        model=getattr(settings, "whisper_model", "base"),
        device="cpu",
        compute_type="int8",
        language=language,
    )


def create_llm():
    try:
        try:
            from pipecat.services.ollama.llm import OLLamaLLMService
        except ImportError:
            from pipecat.services.ollama import OllamaLLMService
    except ImportError as exc:
        raise ModelIntegrationError(
            "Install pipecat-ai[ollama] to use the local Ollama model"
        ) from exc

    return OLLamaLLMService(
        model=getattr(settings, "ollama_model", "llama3.3"),
        base_url=getattr(settings, "ollama_base_url", "http://localhost:11434"),
    )


def create_kokoro_tts(language: str = "en"):
    try:
        try:
            from pipecat.services.kokoro.tts import KokoroTTSService
        except ImportError:
            from pipecat.services.kokoro import KokoroTTSService
    except ImportError as exc:
        raise ModelIntegrationError(
            "Install pipecat-ai[kokoro] to use the local Kokoro model"
        ) from exc

    voice = getattr(
        settings,
        "kokoro_voice_fr" if language == "fr" else "kokoro_voice_en",
        "ff_siwis" if language == "fr" else "af_heart",
    )
    # Kokoro delegates phonemization to espeak, which expects the regional
    # French code instead of the application's short "fr" code.
    tts_language = "fr-fr" if language == "fr" else language
    try:
        return KokoroTTSService(
            settings=KokoroTTSService.Settings(voice=voice, language=tts_language)
        )
    except (AttributeError, TypeError):
        return KokoroTTSService(voice_id=voice)


def create_tts(language: str = "en"):
    elevenlabs_key = getattr(settings, "elevenlabs_api_key", None)
    provider = getattr(settings, "tts_provider", "auto").lower()
    if elevenlabs_key and provider in ("auto", "elevenlabs"):
        try:
            from pipecat.services.elevenlabs.tts import ElevenLabsTTSService

            voice_id = (
                getattr(
                    settings,
                    "elevenlabs_voice_en",
                    getattr(settings, "elevenlabs_voice_id", ELEVENLABS_VOICES["en"]),
                )
                if language == "en"
                else getattr(
                    settings,
                    "elevenlabs_voice_fr",
                    ELEVENLABS_VOICES.get(language, ELEVENLABS_VOICES["en"]),
                )
            )
            return ElevenLabsTTSService(
                api_key=elevenlabs_key,
                voice_id=voice_id,
                model=getattr(settings, "elevenlabs_model", "eleven_multilingual_v2"),
            )
        except Exception:
            # Keep local testing available when the optional package, key, or
            # account is unavailable.
            pass

    return create_kokoro_tts(language)


def create_local_stack(language: str = "en") -> LocalModelStack:
    return LocalModelStack(
        # The browser transport uses faster-whisper through transcriber.py;
        # keep the Pipecat STT service lazy until that transport is adopted.
        stt=None,
        # The current scripted browser transport does not use Ollama for
        # Sarah's prompts. Keep it lazy for a future conversational pipeline.
        llm=None,
        tts=create_tts(language),
    )
