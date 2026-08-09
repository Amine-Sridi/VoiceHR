from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    ollama_model: str = "llama3.3"
    ollama_base_url: str = "http://localhost:11434"
    whisper_model: str = "base"
    anthropic_api_key: Optional[str] = None
    vapi_private_key: Optional[str] = None
    vapi_public_key: Optional[str] = None
    vapi_assistant_en: Optional[str] = None
    vapi_assistant_fr: Optional[str] = None
    resend_api_key: Optional[str] = None
    admin_email: Optional[str] = None
    base_url: str = "http://localhost:8000"

    class Config:
        env_file = ".env"

settings = Settings()
