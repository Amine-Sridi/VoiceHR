import json
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from tests.conftest import create_interview


@pytest.fixture(autouse=True)
def reset_prepared_speech_stacks():
    from backend.services.agent import clear_prepared_stacks

    clear_prepared_stacks()
    yield
    clear_prepared_stacks()


class FakeSocket:
    def __init__(self):
        self.text = []
        self.binary = []

    async def send_text(self, value):
        self.text.append(value)

    async def send_bytes(self, value):
        self.binary.append(value)


def test_sarah_greeting_streams_pcm_audio():
    from backend.services.agent import send_sarah_greeting

    async def stream(*args, **kwargs):
        yield np.array([0.0, 0.5, -0.5], dtype=np.float32), 24000

    socket = FakeSocket()
    tts = SimpleNamespace(
        _kokoro=SimpleNamespace(create_stream=stream),
        _settings=SimpleNamespace(voice="af_heart", language="en"),
    )

    import asyncio
    asyncio.run(send_sarah_greeting(socket, tts, "en"))

    assert '"type": "audio_start"' in socket.text[0]
    assert socket.binary == [b"\x00\x00\xff\x3f\x01\xc0"]
    assert any('"type": "audio_end"' in message for message in socket.text)


def test_local_greeting_is_personalized_and_warm():
    from backend.services.agent import personalized_greeting

    greeting = personalized_greeting("en", "Alex Martin")

    assert greeting.startswith("Hello, Alex Martin.")
    assert "Thank you for taking the time" in greeting
    assert "assessment" in greeting
    assert greeting.endswith("could you tell me a little about yourself?")


def test_conversational_routing_uses_task_coverage_and_acknowledgement():
    from backend.services.agent import conversational_prompt, response_covers_task

    answer = [{"role": "user", "text": "I faced a delivery challenge, took several actions, and the result was positive for the team."}]
    assert response_covers_task(answer, "en", 2)
    prompt = conversational_prompt("en", 3, "What is your view on remote work?", answer)
    assert prompt.startswith("Thanks,")
    assert "remote work" in prompt


def test_candidate_safety_classification_distinguishes_refusal_and_severe_abuse():
    from backend.services.agent import classify_candidate_text

    assert classify_candidate_text("I refuse to answer this question", "en")["refusal"]
    assert classify_candidate_text("I will hurt you", "en")["severe"]
    assert not classify_candidate_text("I faced a difficult challenge at work", "en")["abusive"]


def test_gemini_conversation_decision_uses_structured_response():
    from backend.services import agent

    class FakeModels:
        async def generate_content(self, **kwargs):
            return SimpleNamespace(text=json.dumps({
                "intent": "tangent",
                "reply": "I understand. Let us return to your work experience.",
                "advance_task": False,
                "terminate": False,
                "termination_reason": None,
            }))

    fake_client = SimpleNamespace(aio=SimpleNamespace(models=FakeModels()))
    old_client = agent._gemini_client
    try:
        agent._gemini_client = fake_client
        with patch.object(agent, "settings", SimpleNamespace(gemini_api_key="test-key", gemini_model="gemini-2.5-flash")):
            import asyncio
            decision = asyncio.run(agent.generate_conversation_decision(
                "en", 1, "Tell me about yourself.",
                [{"role": "user", "text": "How are you, Sarah?"}],
                [], 0, 0,
            ))
        assert decision["intent"] == "tangent"
        assert decision["advance_task"] is False
        assert "work experience" in decision["reply"]
    finally:
        agent._gemini_client = old_client


def test_gemini_live_proxy_streams_audio_and_transcript(tmp_path):
    from backend.services import gemini_live
    events = []

    class FakeLiveSession:
        def __init__(self):
            self.audio = []
            self.client_content = []

        async def send_realtime_input(self, **kwargs):
            self.audio.append(kwargs)

        async def send_client_content(self, **kwargs):
            self.client_content.append(kwargs)
            events.append("initial_content")

        async def receive(self):
            yield SimpleNamespace(server_content=SimpleNamespace(
                 input_transcription=SimpleNamespace(text="I manage a product team."),
                 output_transcription=SimpleNamespace(text="Hello, Alex Martin. I'm Sarah, and I'll be conducting your assessment."),
                 model_turn=SimpleNamespace(parts=[
                     SimpleNamespace(inline_data=SimpleNamespace(
                         data=b"sarah-pcm",
                         mime_type="audio/pcm;rate=24000",
                     )),
                 ]),
                 turn_complete=True,
             ))
            await asyncio.sleep(10)

    class FakeLiveContext:
        def __init__(self, session):
            self.session = session

        async def __aenter__(self):
            return self.session

        async def __aexit__(self, *args):
            return None

    class LiveSocket(FakeSocket):
        def __init__(self):
            super().__init__()
            self.messages = [
                {"text": '{"type":"live_audio_start","sample_rate":16000}'},
                {"text": '{"type":"heartbeat"}'},
                {"bytes": b"pcm-audio"},
                {"text": '{"type":"audio_stream_end"}'},
                {"text": '{"type":"full_audio_start"}'},
                {"bytes": b"webm-audio"},
                {"text": '{"type":"full_audio_end"}'},
                {"text": '{"type":"end"}'},
            ]

        async def send_text(self, value):
            super_result = await super().send_text(value)
            if json.loads(value).get("type") == "live_connected":
                events.append("live_connected")
            return super_result

        async def receive(self):
            return self.messages.pop(0)

    session = FakeLiveSession()
    client = SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(
        connect=lambda **kwargs: FakeLiveContext(session)
    )))
    socket = LiveSocket()
    audio_path = str(tmp_path / "live.webm")
    import asyncio
    with patch.object(gemini_live, "settings", SimpleNamespace(
        gemini_api_key="test-key",
        gemini_live_model="test-live-model",
        gemini_live_voice="Kore",
    )), patch("google.genai.Client", return_value=client):
        transcript, _, ended_reason = asyncio.run(gemini_live.run_gemini_live_pipeline(
            socket, "token", "en", audio_path, candidate_name="Alex Martin",
        ))

    assert ended_reason == "completed"
    audio_inputs = [item for item in session.audio if "audio" in item]
    assert audio_inputs[0]["audio"].data == b"pcm-audio"
    assert any("audio_stream_end" in item for item in session.audio)
    assert socket.binary[0] == b"sarah-pcm"
    assert any('"type": "audio_start"' in message for message in socket.text)
    assert any('"type": "audio_end"' in message for message in socket.text)
    assert any(turn["role"] == "user" for turn in transcript)
    assert any(turn["role"] == "assistant" for turn in transcript)
    assert "Alex Martin" in repr(session.client_content)
    assert "Alex Martin" in next(turn["text"] for turn in transcript if turn["role"] == "assistant")
    live_transcript = [json.loads(message) for message in socket.text if message.startswith('{')]
    content_index = next(
        index for index, item in enumerate(socket.text)
        if item.startswith('{') and json.loads(item).get("type") == "live_connected"
    )
    assert session.client_content
    assert content_index > 0
    assert events.index("initial_content") < events.index("live_connected")
    assert any(message.get("type") == "transcript_delta" and message.get("role") == "user" for message in live_transcript)
    assert any(message.get("type") == "transcript_turn_end" and message.get("role") == "user" for message in live_transcript)


def test_gemini_live_transcription_config_uses_interview_language():
    from backend.services.gemini_live import _append_transcription_delta, _live_config
    from google.genai import types

    config = _live_config(types, "prompt", "fr")
    assert config.input_audio_transcription.language_codes == ["fr-FR"]
    assert config.output_audio_transcription.language_codes == ["fr-FR"]
    assert config.thinking_config.thinking_level.value == "MINIMAL"
    assert config.history_config.initial_history_in_client_content is True

    buffer = []
    _append_transcription_delta(buffer, "I manage")
    _append_transcription_delta(buffer, "I manage a team")
    _append_transcription_delta(buffer, " and projects")
    assert "".join(buffer) == "I manage a team and projects"


def test_gemini_live_upstream_failure_preserves_recording_and_is_retryable(tmp_path):
    from backend.services import gemini_live

    class FailingLiveSession:
        async def send_realtime_input(self, **kwargs):
            raise ConnectionError("sent 1011 keepalive ping timeout")

        async def send_client_content(self, **kwargs):
            return None

        async def receive(self):
            await asyncio.sleep(10)
            if False:
                yield None

    class FakeLiveContext:
        def __init__(self, session):
            self.session = session

        async def __aenter__(self):
            return self.session

        async def __aexit__(self, *args):
            return None

    class LiveSocket(FakeSocket):
        def __init__(self):
            super().__init__()
            self.messages = [
                {"text": '{"type":"live_audio_start"}'},
                {"bytes": b"pcm-audio"},
                {"text": '{"type":"full_audio_start"}'},
                {"bytes": b"webm-audio"},
                {"text": '{"type":"full_audio_end"}'},
                {"text": '{"type":"end"}'},
            ]

        async def receive(self):
            return self.messages.pop(0)

    session = FailingLiveSession()
    client = SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(
        connect=lambda **kwargs: FakeLiveContext(session)
    )))
    socket = LiveSocket()
    audio_path = str(tmp_path / "failed-live.webm")
    import asyncio
    with patch.object(gemini_live, "settings", SimpleNamespace(
        gemini_api_key="test-key",
        gemini_live_model="test-live-model",
        gemini_live_voice="Kore",
    )), patch("google.genai.Client", return_value=client):
        transcript, _, ended_reason = asyncio.run(gemini_live.run_gemini_live_pipeline(
            socket, "token", "en", audio_path,
        ))

    assert ended_reason == "gemini_live_error"
    with open(audio_path, "rb") as audio_file:
        assert audio_file.read() == b"webm-audio"
    assert any('"type": "live_error"' in message for message in socket.text)


def test_gemini_live_handshake_failure_drains_recording(tmp_path):
    from backend.services import gemini_live

    class FailingLiveContext:
        async def __aenter__(self):
            raise RuntimeError("3.1 handshake rejected")

        async def __aexit__(self, *args):
            return None

    class LiveSocket(FakeSocket):
        def __init__(self):
            super().__init__()
            self.messages = [
                {"text": '{"type":"full_audio_start"}'},
                {"bytes": b"handshake-failure-recording"},
                {"text": '{"type":"full_audio_end"}'},
                {"text": '{"type":"end"}'},
            ]

        async def receive(self):
            return self.messages.pop(0)

    client = SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(
        connect=lambda **kwargs: FailingLiveContext()
    )))
    socket = LiveSocket()
    audio_path = str(tmp_path / "handshake-failed-live.webm")
    import asyncio
    with patch.object(gemini_live, "settings", SimpleNamespace(
        gemini_api_key="test-key",
        gemini_live_model="test-live-model",
        gemini_live_voice="Kore",
    )), patch("google.genai.Client", return_value=client):
        transcript, _, ended_reason = asyncio.run(gemini_live.run_gemini_live_pipeline(
            socket, "token", "en", audio_path,
        ))

    assert transcript == []
    assert ended_reason == "gemini_live_error"
    with open(audio_path, "rb") as audio_file:
        assert audio_file.read() == b"handshake-failure-recording"
    assert any('"type": "live_error"' in message for message in socket.text)


def test_gemini_live_interrupted_resets_audio_state(tmp_path):
    """Verify that server_content.interrupted clears audio_active and output text."""
    from backend.services import gemini_live

    class InterruptedLiveSession:
        def __init__(self):
            self.audio = []
            self.client_content = []

        async def send_realtime_input(self, **kwargs):
            self.audio.append(kwargs)

        async def send_client_content(self, **kwargs):
            self.client_content.append(kwargs)

        async def receive(self):
            # First: model starts speaking (audio data)
            yield SimpleNamespace(server_content=SimpleNamespace(
                input_transcription=None,
                output_transcription=SimpleNamespace(text="Hello, let me "),
                model_turn=SimpleNamespace(parts=[
                    SimpleNamespace(inline_data=SimpleNamespace(data=b"\x00\x01")),
                ]),
                turn_complete=False,
                generation_complete=False,
                interrupted=False,
            ))
            # Second: interrupted by candidate barge-in
            yield SimpleNamespace(server_content=SimpleNamespace(
                input_transcription=None,
                output_transcription=None,
                model_turn=None,
                turn_complete=False,
                generation_complete=False,
                interrupted=True,
            ))
            # Third: new response after interruption (turn completes)
            yield SimpleNamespace(server_content=SimpleNamespace(
                input_transcription=SimpleNamespace(text="I have a question."),
                output_transcription=SimpleNamespace(text="Of course."),
                model_turn=SimpleNamespace(parts=[]),
                turn_complete=True,
                generation_complete=False,
                interrupted=False,
            ))
            await asyncio.sleep(10)

    class FakeLiveContext:
        def __init__(self, session):
            self.session = session

        async def __aenter__(self):
            return self.session

        async def __aexit__(self, *args):
            return None

    class LiveSocket(FakeSocket):
        def __init__(self):
            super().__init__()
            self.messages = [
                {"text": '{"type":"live_audio_start","sample_rate":16000}'},
                {"text": '{"type":"end"}'},
            ]

        async def receive(self):
            return self.messages.pop(0)

    session = InterruptedLiveSession()
    client = SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(
        connect=lambda **kwargs: FakeLiveContext(session)
    )))
    socket = LiveSocket()
    audio_path = str(tmp_path / "interrupted-live.webm")
    import asyncio
    with patch.object(gemini_live, "settings", SimpleNamespace(
        gemini_api_key="test-key",
        gemini_live_model="test-live-model",
        gemini_live_voice="Kore",
    )), patch("google.genai.Client", return_value=client):
        transcript, _, ended_reason = asyncio.run(gemini_live.run_gemini_live_pipeline(
            socket, "token", "en", audio_path,
        ))

    assert ended_reason == "completed"
    # The interruption closes the first audio turn. The replacement response
    # has no audio payload in this fixture, so it does not emit another end.
    text_msgs = [json.loads(m) for m in socket.text if m.startswith("{")]
    audio_end_msgs = [m for m in text_msgs if m.get("type") == "audio_end"]
    assert len(audio_end_msgs) == 1
    # The assistant transcript should contain "Of course." (the post-interrupt response)
    assert any("Of course" in t.get("text", "") for t in transcript if t.get("role") == "assistant")


def test_gemini_live_upstream_silence_triggers_watchdog(tmp_path):
    """When Gemini sends no messages, the watchdog should trigger a live_error."""
    from backend.services import gemini_live

    class SilentLiveSession:
        async def send_realtime_input(self, **kwargs):
            pass

        async def send_client_content(self, **kwargs):
            pass

        async def receive(self):
            # Start a model turn, then stop sending messages mid-response.
            yield SimpleNamespace(server_content=SimpleNamespace(
                input_transcription=None,
                output_transcription=None,
                model_turn=SimpleNamespace(parts=[
                    SimpleNamespace(inline_data=SimpleNamespace(data=b"\x00\x01")),
                ]),
                turn_complete=False,
                generation_complete=False,
                interrupted=False,
            ))
            await asyncio.sleep(60)

    class FakeLiveContext:
        def __init__(self, session):
            self.session = session

        async def __aenter__(self):
            return self.session

        async def __aexit__(self, *args):
            return None

    class LiveSocket(FakeSocket):
        def __init__(self):
            super().__init__()
            self.messages = [
                {"text": '{"type":"live_audio_start","sample_rate":16000}'},
            ]
            self._heartbeat_count = 0

        async def receive(self):
            if self.messages:
                return self.messages.pop(0)
            # Simulate heartbeats arriving while Gemini stays silent.
            # Small sleep so the watchdog timeout (0.05s) fires quickly.
            self._heartbeat_count += 1
            if self._heartbeat_count > 100:
                return {"text": '{"type":"end"}'}
            await asyncio.sleep(0.01)
            return {"text": '{"type":"heartbeat"}'}

    session = SilentLiveSession()
    client = SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(
        connect=lambda **kwargs: FakeLiveContext(session)
    )))
    socket = LiveSocket()
    audio_path = str(tmp_path / "silent-live.webm")
    import asyncio
    # Patch the timeout to 0.05s so the test runs fast
    with patch.object(gemini_live, "settings", SimpleNamespace(
        gemini_api_key="test-key",
        gemini_live_model="test-live-model",
        gemini_live_voice="Kore",
    )), patch("google.genai.Client", return_value=client), \
         patch.object(gemini_live, "GEMINI_SILENCE_TIMEOUT", 0.05):
        transcript, _, ended_reason = asyncio.run(gemini_live.run_gemini_live_pipeline(
            socket, "token", "en", audio_path,
        ))

    assert ended_reason == "gemini_live_error"
    assert any('"type": "live_error"' in message for message in socket.text)


def test_progress_events_include_completed_tasks_and_phase():
    from backend.services.agent import announce_task

    import asyncio
    socket = FakeSocket()
    asyncio.run(announce_task(
        socket, 2, "Tell me about a challenge.", completed=[1],
        follow_ups_used=1, phase="discussion",
    ))

    progress = next(json.loads(message) for message in socket.text if '"type": "progress"' in message)
    assert progress["completed"] == [1]
    assert progress["follow_ups_used"] == 1
    assert progress["phase"] == "discussion"


def test_french_kokoro_uses_supported_phonemizer_language():
    from backend.services.agent import send_sarah_greeting

    requested = {}

    async def stream(text, **kwargs):
        requested.update(kwargs)
        yield np.array([0.0, 0.5], dtype=np.float32), 24000

    socket = FakeSocket()
    tts = SimpleNamespace(
        _kokoro=SimpleNamespace(create_stream=stream),
        _settings=SimpleNamespace(voice="ff_siwis", language="fr"),
    )

    import asyncio
    asyncio.run(send_sarah_greeting(socket, tts, "fr"))

    assert requested["lang"] == "fr-fr"


def test_sarah_greeting_streams_elevenlabs_pcm_audio():
    from backend.services.agent import send_sarah_greeting

    class FakeResponse:
        content = b"elevenlabs-pcm"

        def raise_for_status(self):
            return None

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return FakeResponse()

    socket = FakeSocket()
    elevenlabs_tts = SimpleNamespace()
    fake_settings = SimpleNamespace(
        elevenlabs_api_key="test-key",
        elevenlabs_voice_id="test-voice",
    )

    import asyncio
    with patch("backend.services.agent.settings", fake_settings), \
         patch("backend.services.agent.httpx.AsyncClient", return_value=FakeClient()):
        asyncio.run(send_sarah_greeting(socket, elevenlabs_tts, "en"))

    assert socket.binary == [b"elevenlabs-pcm"]
    assert '"type": "audio_start"' in socket.text[0]
    assert any('"type": "audio_end"' in message for message in socket.text)


def test_elevenlabs_stream_uses_natural_voice_settings():
    from backend.services.agent import speak_text

    class FakeResponse:
        content = b"elevenlabs-pcm"

        def raise_for_status(self):
            return None

    class FakeClient:
        last_kwargs = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            FakeClient.last_kwargs = kwargs
            return FakeResponse()

    socket = FakeSocket()
    fake_settings = SimpleNamespace(
        elevenlabs_api_key="test-key",
        elevenlabs_voice_en="natural-en",
        elevenlabs_voice_fr="natural-fr",
        elevenlabs_model="eleven_multilingual_v2",
        elevenlabs_stability=0.42,
        elevenlabs_similarity_boost=0.78,
        elevenlabs_style=0.20,
        elevenlabs_speaker_boost=True,
    )

    import asyncio
    with patch("backend.services.agent.settings", fake_settings), \
         patch("backend.services.agent.httpx.AsyncClient", return_value=FakeClient()):
        asyncio.run(speak_text(socket, SimpleNamespace(), "Bonjour", "fr"))

    assert FakeClient.last_kwargs["json"] == {
        "text": "Bonjour",
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {
            "stability": 0.42,
            "similarity_boost": 0.78,
            "style": 0.20,
            "use_speaker_boost": True,
        },
    }


def test_turn_audio_is_transcribed_and_advances_task():
    from backend.services.agent import run_sarah_pipeline

    class SessionSocket(FakeSocket):
        def __init__(self):
            super().__init__()
            self.messages = [
                {"text": '{"type":"speech_start"}'},
                {"text": '{"type":"turn_audio_start"}'},
                {"bytes": b"turn-audio"},
                {"text": '{"type":"turn_audio_end"}'},
                {"text": '{"type":"heartbeat"}'},
                {"text": '{"type":"end"}'},
            ]

        async def receive(self):
            return self.messages.pop(0)

    fake_stack = SimpleNamespace(tts=SimpleNamespace())
    socket = SessionSocket()
    import asyncio
    with patch("backend.services.agent.create_local_stack", return_value=fake_stack), \
         patch("backend.services.agent.settings", SimpleNamespace(elevenlabs_api_key=None, whisper_model="base")), \
         patch("backend.services.agent.transcribe_turn", new=AsyncMock(return_value=[
             {"role": "user", "text": "I manage large projects", "timestamp": 1},
         ])), \
         patch("backend.services.agent.speak_text", new=AsyncMock()):
        transcript, _, ended_reason = asyncio.run(run_sarah_pipeline(socket, "token", "en", "storage/test-turn.webm"))

    assert any(turn["role"] == "user" for turn in transcript)
    assert any("challenge" in turn["text"] for turn in transcript if turn["role"] == "assistant")
    assert ended_reason == "completed"
    if os.path.exists("storage/test-turn.webm"):
        os.unlink("storage/test-turn.webm")


def test_turn_audio_processing_error_is_reported_to_browser():
    from backend.services.agent import run_sarah_pipeline

    class FailedTurnSocket(FakeSocket):
        def __init__(self):
            super().__init__()
            self.messages = [
                {"text": '{"type":"turn_audio_start"}'},
                {"bytes": b"turn-audio"},
                {"text": '{"type":"turn_audio_end"}'},
                {"text": '{"type":"end"}'},
            ]

        async def receive(self):
            return self.messages.pop(0)

    fake_stack = SimpleNamespace(tts=SimpleNamespace())
    socket = FailedTurnSocket()
    import asyncio
    with patch("backend.services.agent.create_local_stack", return_value=fake_stack), \
         patch("backend.services.agent.settings", SimpleNamespace(elevenlabs_api_key=None, whisper_model="base")), \
         patch("backend.services.agent.transcribe_turn", new=AsyncMock(side_effect=RuntimeError("test transcription failure"))), \
         patch("backend.services.agent.speak_text", new=AsyncMock()):
        transcript, _, ended_reason = asyncio.run(run_sarah_pipeline(
            socket, "token", "en", "storage/test-turn-error.webm",
        ))

    messages = [json.loads(message) for message in socket.text]
    assert any(message.get("type") == "server_error" for message in messages)
    assert ended_reason == "completed"
    if os.path.exists("storage/test-turn-error.webm"):
        os.unlink("storage/test-turn-error.webm")


def test_repeated_refusal_terminates_session():
    from backend.services.agent import run_sarah_pipeline

    class RefusalSocket(FakeSocket):
        def __init__(self):
            super().__init__()
            refusal = '{"type":"transcript","text":"I refuse to answer this question"}'
            self.messages = [{"text": refusal}, {"text": refusal}, {"text": '{"type":"end"}'}]

        async def receive(self):
            return self.messages.pop(0)

    fake_stack = SimpleNamespace(tts=SimpleNamespace())
    socket = RefusalSocket()
    import asyncio
    with patch("backend.services.agent.create_local_stack", return_value=fake_stack), \
         patch("backend.services.agent.settings", SimpleNamespace(elevenlabs_api_key=None, whisper_model="base")), \
         patch("backend.services.agent.speak_text", new=AsyncMock()):
        transcript, _, ended_reason = asyncio.run(run_sarah_pipeline(socket, "token", "en", "storage/test-refusal.webm"))

    assert ended_reason == "candidate_refused"
    assert any(json.loads(message).get("type") == "conversation_terminated" for message in socket.text)
    assert transcript[-1]["termination_reason"] == "candidate_refused"
    if os.path.exists("storage/test-refusal.webm"):
        os.unlink("storage/test-refusal.webm")


def test_completed_interview_ignores_stale_ready_message():
    from backend.services.agent import run_sarah_pipeline

    class CompletedSessionSocket(FakeSocket):
        def __init__(self):
            super().__init__()
            answer = '{"type":"transcript","text":"I have a detailed answer"}'
            self.messages = [{"text": answer} for _ in range(4)] + [
                {"text": '{"type":"heartbeat"}'},
                {"text": '{"type":"ready_for_candidate"}'},
                {"text": '{"type":"end"}'},
            ]

        async def receive(self):
            return self.messages.pop(0)

    fake_stack = SimpleNamespace(tts=SimpleNamespace())
    socket = CompletedSessionSocket()
    import asyncio
    with patch("backend.services.agent.create_local_stack", return_value=fake_stack), \
         patch("backend.services.agent.settings", SimpleNamespace(elevenlabs_api_key=None, whisper_model="base")), \
         patch("backend.services.agent.speak_text", new=AsyncMock()):
        transcript, _, ended_reason = asyncio.run(run_sarah_pipeline(socket, "token", "en", "storage/test-complete.webm"))

    assistant_text = [turn["text"] for turn in transcript if turn["role"] == "assistant"]
    assert assistant_text[-1].startswith("Thank you so much")
    assert not any("To begin" in text for text in assistant_text[1:])
    assert ended_reason == "completed"
    if os.path.exists("storage/test-complete.webm"):
        os.unlink("storage/test-complete.webm")


def test_websocket_session_completes_and_processes(client, db):
    token = create_interview(db, token="ws-token", status="active")

    async def fake_pipeline(websocket, token, language, audio_path, *, candidate_name):
        assert candidate_name == "Test User"
        await websocket.send_text('{"type":"ready"}')
        message = await websocket.receive()
        assert message["text"] == '{"type":"end"}'
        return [{"role": "user", "text": "Hello", "timestamp": 1}], 10

    with patch("backend.api.routes.session.run_sarah_pipeline", new=fake_pipeline), \
         patch("backend.api.routes.session.process_interview", new=AsyncMock()) as process:
        with client.websocket_connect(f"/ws/interview/{token}") as websocket:
            assert websocket.receive_json() == {"type": "ready"}
            websocket.send_text('{"type":"end"}')

    process.assert_awaited_once()
    row = db.execute("SELECT status FROM interviews WHERE token = ?", (token,)).fetchone()
    assert row["status"] == "active"


def test_websocket_rejects_non_active_interview(client, db):
    token = create_interview(db, token="pending-ws-token", status="pending")
    with client.websocket_connect(f"/ws/interview/{token}") as websocket:
        try:
            websocket.receive()
        except Exception as exc:
            assert "1008" in str(exc) or "WebSocketDisconnect" in type(exc).__name__


def test_local_webm_to_report_flow(client, db):
    """Exercise the real local session boundary from audio to persisted report."""
    token = create_interview(db, token="local-flow-token", status="active")
    transcript = [
        {"role": "user", "text": "I manage projects and teams.", "timestamp": 10},
        {"role": "user", "text": "I solved a delivery problem.", "timestamp": 120},
        {"role": "user", "text": "Remote work can improve focus.", "timestamp": 300},
    ]
    scores = {
        "overall_score": 78,
        "cefr_level": "B2",
        "confidence": "high",
        "fluency_score": 80,
        "vocabulary_score": 75,
        "grammar_score": 72,
        "pronunciation_score": 82,
        "comprehension_score": 85,
        "strengths": [],
        "concerns": [],
        "evidence": [],
        "candidate_speaking_time": 420,
        "word_count": 150,
    }
    fake_stack = MagicMock()
    fake_clock = SimpleNamespace(monotonic=MagicMock(side_effect=[0, 650]))

    with patch("backend.services.agent.create_local_stack", return_value=fake_stack), \
         patch("backend.services.agent.transcribe_audio", return_value=transcript), \
         patch("backend.services.agent.time", fake_clock), \
         patch("backend.services.processing.evaluate", new=AsyncMock(return_value=scores)), \
         patch("backend.services.processing.send_report_email", new=AsyncMock(return_value=True)):
        with client.websocket_connect(f"/ws/interview/{token}") as websocket:
            assert websocket.receive_json() == {"type": "ready"}
            websocket.send_bytes(b"browser-webm-audio")
            websocket.send_text('{"type":"end"}')

    row = db.execute(
        "SELECT id, status FROM interviews WHERE token = ?", (token,)
    ).fetchone()
    assert row["status"] == "completed"

    recording = db.execute(
        "SELECT recording_path, transcript_path, duration_seconds, raw_transcript "
        "FROM recordings WHERE interview_id = ?", (row["id"],)
    ).fetchone()
    assert recording["recording_path"].endswith(".webm")
    assert recording["duration_seconds"] == 650
    assert recording["raw_transcript"]

    report = db.execute(
        "SELECT overall_score, cefr_level FROM reports WHERE interview_id = ?", (row["id"],)
    ).fetchone()
    assert report["overall_score"] == 78
    assert report["cefr_level"] == "B2"

    if os.path.exists(recording["recording_path"]):
        os.unlink(recording["recording_path"])
