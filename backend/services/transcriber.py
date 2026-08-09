def transcribe_audio(audio_path: str, model_name: str = "base") -> list[dict]:
    """Transcribe a locally recorded file with faster-whisper."""
    try:
        from faster_whisper import WhisperModel

        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        segments, _ = model.transcribe(audio_path)
        return [
            {"role": "user", "text": segment.text.strip(), "timestamp": segment.start}
            for segment in segments
            if segment.text.strip()
        ]
    except Exception:
        # A failed local model should still leave a recording and report.
        return []
