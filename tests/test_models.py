from types import SimpleNamespace
from unittest.mock import patch


def test_elevenlabs_tts_is_selected_per_language():
    from backend.services.models import create_tts

    fake_settings = SimpleNamespace(
        elevenlabs_api_key="test-eleven-key",
        elevenlabs_voice_id="fallback-voice",
    )
    with patch("backend.services.models.settings", fake_settings), \
         patch("pipecat.services.elevenlabs.tts.ElevenLabsTTSService") as elevenlabs:
        result = create_tts("fr")

    assert result is elevenlabs.return_value
    elevenlabs.assert_called_once_with(
        api_key="test-eleven-key",
        voice_id="XB0fDUnXU5powFXDhCwa",
        model="eleven_multilingual_v2",
    )


def test_tts_falls_back_to_kokoro_when_elevenlabs_fails():
    from backend.services.models import create_tts

    fake_settings = SimpleNamespace(
        elevenlabs_api_key="test-eleven-key",
        elevenlabs_voice_id="fallback-voice",
        kokoro_voice_en="af_heart",
        kokoro_voice_fr="ff_siwis",
    )
    with patch("backend.services.models.settings", fake_settings), \
         patch("pipecat.services.elevenlabs.tts.ElevenLabsTTSService", side_effect=RuntimeError("credits exhausted")), \
         patch("pipecat.services.kokoro.tts.KokoroTTSService") as kokoro:
        result = create_tts("en")

    assert result is kokoro.return_value
    kokoro.assert_called_once()
