from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


ELEVENLABS_VOICES = {
    "en": "EXAVITQu4vr4xnSDxMaL",  # Sarah
    "fr": "XB0fDUnXU5powFXDhCwa",  # Charlotte
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Evaluator provider. Gemini is the hosted option; Ollama remains available
    # for fully local development.
    llm_provider: str = "gemini"
    ollama_model: str = "llama3.3"
    ollama_base_url: str = "http://localhost:11434"
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_evaluation_model: str = "gemini-3.1-flash-lite-preview"
    gemini_live_enabled: bool = False
    gemini_live_model: str = "gemini-3.1-flash-live-preview"
    gemini_live_voice: str = "Kore"
    whisper_model: str = "base"
    kokoro_voice_en: str = "af_heart"
    kokoro_voice_fr: str = "ff_siwis"
    tts_provider: str = "auto"
    elevenlabs_api_key: Optional[str] = None
    elevenlabs_voice_id: str = "EXAVITQu4vr4xnSDxMaL"
    elevenlabs_voice_en: str = "EXAVITQu4vr4xnSDxMaL"
    elevenlabs_voice_fr: str = "XB0fDUnXU5powFXDhCwa"
    elevenlabs_model: str = "eleven_multilingual_v2"
    elevenlabs_stability: float = 0.42
    elevenlabs_similarity_boost: float = 0.78
    elevenlabs_style: float = 0.20
    elevenlabs_speaker_boost: bool = True
    anthropic_api_key: Optional[str] = None
    anthropic_model: str = "claude-sonnet-4-6"
    vapi_private_key: Optional[str] = None
    vapi_public_key: Optional[str] = None
    vapi_assistant_en: Optional[str] = None
    vapi_assistant_fr: Optional[str] = None
    resend_api_key: Optional[str] = None
    admin_email: Optional[str] = None
    report_email_timeout_seconds: float = 180.0
    base_url: str = "http://localhost:8000"

settings = Settings()
