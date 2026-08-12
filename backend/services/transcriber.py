import threading


_whisper_models = {}
_whisper_lock = threading.Lock()


def get_whisper_model(model_name: str = "base"):
    """Load a faster-whisper model once and reuse it across turns."""
    with _whisper_lock:
        model = _whisper_models.get(model_name)
        if model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError:
                return None
            model = WhisperModel(model_name, device="cpu", compute_type="int8")
            _whisper_models[model_name] = model
        return model


def preload_whisper(model_name: str = "base") -> None:
    """Force model loading before the candidate starts speaking."""
    if get_whisper_model(model_name) is None:
        raise RuntimeError("Install faster-whisper to use speech recognition")


def transcribe_audio(audio_path: str, model_name: str = "base") -> list[dict]:
    """Transcribe a locally recorded file with faster-whisper."""
    try:
        model = get_whisper_model(model_name)
        if model is None:
            return []
        segments, _ = model.transcribe(audio_path)
        return [
            {"role": "user", "text": segment.text.strip(), "timestamp": segment.start}
            for segment in segments
            if segment.text.strip()
        ]
    except Exception:
        # A failed local model should still leave a recording and report.
        return []
