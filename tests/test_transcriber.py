import sys
from types import SimpleNamespace


def test_whisper_model_is_loaded_once(monkeypatch):
    from backend.services import transcriber

    created = []

    class FakeWhisperModel:
        def __init__(self, *args, **kwargs):
            created.append((args, kwargs))

        def transcribe(self, _audio_path):
            return [], None

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeWhisperModel))
    transcriber._whisper_models.clear()

    transcriber.transcribe_audio("first.webm")
    transcriber.transcribe_audio("second.webm")

    assert len(created) == 1
