import json
import os
import time

from backend.core.config import settings
from backend.services.transcriber import transcribe_audio


async def run_sarah_pipeline(websocket, token: str, language: str, audio_path: str):
    """Run the local session transport.

    Pipecat can be plugged into this boundary without changing the session
    route. The lightweight transport below keeps the app usable before the
    optional Pipecat dependencies are installed and records the browser audio.
    """
    del token, language
    os.makedirs(os.path.dirname(audio_path), exist_ok=True)
    audio_chunks = []
    transcript = []
    started = time.monotonic()

    await websocket.send_text(json.dumps({"type": "ready"}))
    while True:
        message = await websocket.receive()
        if message.get("type") == "websocket.disconnect":
            raise ConnectionError("candidate disconnected")
        if message.get("bytes"):
            audio_chunks.append(message["bytes"])
        elif message.get("text"):
            try:
                event = json.loads(message["text"])
            except json.JSONDecodeError:
                event = {"type": message["text"]}
            if event.get("type") == "transcript":
                transcript.append({
                    "role": event.get("role", "user"),
                    "text": event.get("text", ""),
                    "timestamp": event.get("timestamp", time.monotonic() - started),
                })
            if event.get("type") == "end":
                break

    with open(audio_path, "wb") as audio_file:
        for chunk in audio_chunks:
            audio_file.write(chunk)
    if not transcript and os.path.getsize(audio_path):
        transcript = transcribe_audio(audio_path, getattr(settings, "whisper_model", "base"))
    return transcript, time.monotonic() - started
