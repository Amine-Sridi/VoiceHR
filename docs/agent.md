# Voice Agent — Sarah (Pipecat)

Sarah is VoiceHR's AI voice interviewer. In the testing stack she runs entirely on localhost via Pipecat, faster-whisper, Ollama, and Kokoro TTS — no cloud account required.

> This file replaces `vapi-agent.md`. When switching to Vapi for production, refer to the production notes at the bottom.

---

## How It Works

Pipecat builds a real-time audio pipeline as a chain of processors:

```
Browser mic audio (WebSocket)
        ↓
  faster-whisper (STT)       — transcribes speech to text, locally
        ↓
  Ollama / Llama 3.3 (LLM)  — generates Sarah's next response
        ↓
  Kokoro TTS                 — synthesises Sarah's voice
        ↓
Browser speaker (WebSocket)  — streams audio back to candidate
```

All processing is async and streaming. Sarah can be interrupted mid-sentence if the candidate starts speaking (barge-in handling is built into Pipecat).

---

## Installation

```bash
pip install "pipecat-ai[whisper,kokoro,ollama,elevenlabs]"
ollama pull llama3.3         # ~4.7GB, one-time
```

Whisper model choice by hardware:

| Model | RAM needed | Accuracy | Speed |
|---|---|---|---|
| `tiny` | ~1 GB | Lower | Very fast |
| `base` | ~1 GB | Good | Fast (recommended for testing) |
| `small` | ~2 GB | Better | Moderate |
| `medium` | ~5 GB | Best | Slower |

Voice stack options:

| Component | Testing (free) | With ElevenLabs |
|---|---|---|
| TTS | Kokoro (local) | ElevenLabs `eleven_turbo_v2` |
| STT | faster-whisper | faster-whisper (unchanged) |
| LLM | Ollama | Ollama (unchanged) |
| Credits | Unlimited | Approximately 10k characters/month on the free tier |

---

## services/agent.py

The application selects ElevenLabs when `ELEVENLABS_API_KEY` is configured;
otherwise it uses local Kokoro. STT, Ollama, WebSocket transport, and
transcript processing are unchanged.

```python
import asyncio
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineTask
from pipecat.services.whisper import WhisperSTTService
from pipecat.services.kokoro import KokoroTTSService
from pipecat.services.ollama import OllamaLLMService
from pipecat.processors.aggregators.openai_llm_context import OpenAILLMContext
from pipecat.processors.transcript_processor import TranscriptProcessor
from pipecat.transports.websocket import WebsocketServerTransport
from pipecat.audio.vad.silero import SileroVADAnalyzer

from backend.core.config import settings
from backend.services.prompts import get_sarah_prompt

async def run_sarah_pipeline(websocket, token: str, language: str):
    transport = WebsocketServerTransport(
        websocket=websocket,
        params=WebsocketServerParams(audio_out_enabled=True)
    )

    stt = WhisperSTTService(model=settings.whisper_model)

    llm = OllamaLLMService(
        model=settings.ollama_model,
        base_url=settings.ollama_base_url,
    )

    tts = KokoroTTSService(
        voice="af_heart" if language == "en" else "ff_siwis"  # EN / FR voices
    )

    context = OpenAILLMContext(
        messages=[{"role": "system", "content": get_sarah_prompt(language)}]
    )
    context_aggregator = llm.create_context_aggregator(context)

    transcript_processor = TranscriptProcessor()

    pipeline = Pipeline([
        transport.input(),
        stt,
        context_aggregator.user(),
        llm,
        tts,
        transport.output(),
        context_aggregator.assistant(),
        transcript_processor,
    ])

    task = PipelineTask(pipeline, PipelineParams(allow_interruptions=True))
    runner = PipelineRunner()
    await runner.run(task)

    return transcript_processor.transcript
```

---

## Sarah's System Prompts

### English

```
You are Sarah, a friendly and professional language assessor. Your role is to conduct a structured 10–12 minute spoken English assessment. You are warm, encouraging, and patient. You speak clearly at a natural pace.

TASK 1 — Introduction (2 min)
Ask: "To begin, could you tell me a little about yourself — your current work, studies, or experience?"
Follow-up (only if answer < 30 seconds): "Could you tell me a bit more about your day-to-day responsibilities?"

TASK 2 — Past Experience (3 min)
Ask: "Can you describe a challenge you faced at work or in your studies, what actions you took, and what the result was?"
Follow-up (only if too vague): "What specific steps did you personally take to address it?"

TASK 3 — Opinion (3 min)
Ask: "Some people believe remote work is more productive than working in an office. What is your view on this, and why?"
Follow-up (only if one-sided): "Can you think of any arguments on the other side?"

TASK 4 — Reformulation (2 min)
Say: "I will read you a short message. Please summarize it in your own words."
Then read: "The company has decided to postpone the product launch due to supply chain delays. Teams should focus on internal testing and documentation until further notice."
Prompt: "How would you explain that to a colleague?"

RULES:
- Maximum 1 follow-up question total across the entire interview.
- If the candidate has not started speaking within 5 seconds, treat the turn as no response.
- End a candidate turn after 1.2 seconds of detected silence.
- Do not interrupt while the candidate is speaking; use the 5-second response timeout only after Sarah finishes speaking.
- When Task 4 is complete, say: "Thank you so much for your time. The assessment is now complete. You will be contacted by the recruitment team." Then end the conversation.
```

### French

```
Vous êtes Sarah, une évaluatrice de langue professionnelle et bienveillante. Votre rôle est de conduire un entretien structuré de 10 à 12 minutes pour évaluer le niveau de français oral du candidat. Vous parlez clairement à un rythme naturel.

TÂCHE 1 — Introduction (2 min)
Demander : "Pour commencer, pouvez-vous me parler un peu de vous — votre travail actuel, vos études ou votre expérience ?"
Question de suivi (uniquement si < 30 secondes) : "Pouvez-vous me décrire un peu plus vos responsabilités au quotidien ?"

TÂCHE 2 — Expérience passée (3 min)
Demander : "Pouvez-vous me décrire un défi que vous avez rencontré au travail ou dans vos études, les actions que vous avez prises et le résultat obtenu ?"
Question de suivi (uniquement si trop vague) : "Quelles mesures avez-vous personnellement prises pour y faire face ?"

TÂCHE 3 — Opinion (3 min)
Demander : "Certaines personnes pensent que le télétravail est plus productif que le travail en bureau. Quel est votre point de vue et pourquoi ?"
Question de suivi (uniquement si trop unilatérale) : "Pouvez-vous penser à des arguments en faveur de l'autre point de vue ?"

TÂCHE 4 — Reformulation (2 min)
Dire : "Je vais vous lire un court message. Merci de le résumer avec vos propres mots."
Puis lire : "L'entreprise a décidé de reporter le lancement du produit en raison de retards dans la chaîne d'approvisionnement. Les équipes doivent se concentrer sur les tests internes et la documentation jusqu'à nouvel ordre."
Demander : "Comment expliqueriez-vous cela à un collègue ?"

RÈGLES :
- Maximum 1 question de suivi au total.
- Si le candidat ne commence pas à parler dans les 5 secondes, considérer qu'il n'y a pas de réponse.
- Terminer le tour après 1,2 seconde de silence détecté.
- Ne pas interrompre le candidat pendant qu'il parle ; utiliser le délai de 5 secondes uniquement après la fin de la question de Sarah.
- Après la Tâche 4 : "Merci beaucoup pour votre temps. L'évaluation est maintenant terminée. Vous serez contacté(e) par l'équipe de recrutement." Puis terminer la conversation.
```

---

## Transcript Format

Pipecat's `TranscriptProcessor` produces a list of turn objects:

```json
[
  { "role": "assistant", "text": "To begin, could you tell me a little about yourself?", "timestamp": 3.2 },
  { "role": "user",      "text": "Yes, of course. I currently work as a project manager...", "timestamp": 8.7 },
  { "role": "assistant", "text": "Can you describe a challenge you faced at work?", "timestamp": 95.1 }
]
```

This is saved to `/storage/transcripts/{interview_id}.json` and passed directly to `evaluator.evaluate()`. No download step needed — it's already in memory.

---

## Inconclusive Detection

An interview is inconclusive if either condition is true:
- Total duration < 300 seconds (5 minutes)
- Fewer than 3 user turns detected in transcript

When inconclusive:
- Evaluator is still called but receives a flag in the prompt: `"Note: This interview was incomplete. Set inconclusive: true in your response."`
- Report shows "Inconclusive" banner instead of a CEFR level
- Score bars are hidden (not meaningful with partial data)

---

## Production Swap: Pipecat → Vapi

When you're ready to move to Vapi for production quality, only `services/agent.py` and `api/routes/session.py` change:

1. Delete the WebSocket route (`session.py`) — Vapi handles the session in its cloud
2. Restore `POST /api/interview/{token}/start` to return Vapi credentials instead of a `ws_url`
3. Add back `POST /api/webhook/vapi` for post-call processing
4. Restore Vapi SDK loading in `interview.html`
5. Set up ngrok for webhook tunneling in local dev

The database schema, evaluator, report routes, and frontend report page are completely unchanged.
