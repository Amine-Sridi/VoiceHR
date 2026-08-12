import json
import os
from datetime import datetime

import httpx
from fastapi import APIRouter, BackgroundTasks

from backend.core.config import settings
from backend.core.security import generate_report_token
from backend.database import DB_PATH
from backend.services.evaluator import evaluate
from backend.services.mailer import send_report_email

import sqlite3

router = APIRouter()


async def process_interview(payload: dict):
    call = payload.get("call", {})
    call_id = call.get("id")
    transcript = call.get("transcript", [])
    recording_url = call.get("recordingUrl")
    duration_seconds = call.get("durationSeconds", 0)
    ended_reason = call.get("endedReason", "")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM interviews WHERE vapi_call_id = ?", (call_id,)).fetchone()
        if not row:
            return

        interview_id = row["id"]
        inconclusive = duration_seconds < 300

        if ended_reason in ("openai-error", "twilio-error", "vapi-error") and row["retry_count"] < 1:
            conn.execute(
                "UPDATE interviews SET status = 'pending', retry_count = retry_count + 1 WHERE id = ?",
                (interview_id,),
            )
            conn.commit()
            return

        os.makedirs("storage/recordings", exist_ok=True)
        os.makedirs("storage/transcripts", exist_ok=True)

        recording_path = None
        if recording_url:
            async with httpx.AsyncClient() as client:
                resp = await client.get(recording_url, follow_redirects=True)
                if resp.status_code == 200:
                    recording_path = f"storage/recordings/{interview_id}.webm"
                    with open(recording_path, "wb") as f:
                        f.write(resp.content)

        transcript_path = f"storage/transcripts/{interview_id}.json"
        with open(transcript_path, "w", encoding="utf-8") as f:
            json.dump(transcript, f, ensure_ascii=False)

        scores = await evaluate(
            transcript,
            language=row["language"],
            inconclusive=inconclusive,
            duration_seconds=duration_seconds,
        )

        report_token = generate_report_token()
        now = datetime.utcnow().isoformat()

        status = "inconclusive" if inconclusive else "completed"

        conn.execute(
            """INSERT INTO reports (interview_id, report_token, overall_score, cefr_level, confidence,
               inconclusive, fluency_score, vocabulary_score, grammar_score, pronunciation_score,
               comprehension_score, strengths, concerns, evidence, candidate_speaking_time,
               word_count, evaluation_status, evaluation_error, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                interview_id,
                report_token,
                scores.get("overall_score"),
                scores.get("cefr_level"),
                scores.get("confidence"),
                1 if inconclusive else 0,
                scores.get("fluency_score"),
                scores.get("vocabulary_score"),
                scores.get("grammar_score"),
                scores.get("pronunciation_score"),
                scores.get("comprehension_score"),
                json.dumps(scores.get("strengths", [])),
                json.dumps(scores.get("concerns", [])),
                json.dumps(scores.get("evidence", [])),
                scores.get("candidate_speaking_time"),
                scores.get("word_count"),
                scores.get("evaluation_status", "failed" if scores.get("overall_score") is None else "completed"),
                scores.get("error"),
                now,
            ),
        )

        conn.execute(
            """INSERT INTO recordings (interview_id, recording_path, transcript_path, duration_seconds, ended_reason, raw_transcript)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (interview_id, recording_path, transcript_path, duration_seconds, ended_reason, json.dumps(transcript)),
        )

        conn.execute(
            "UPDATE interviews SET status = ?, completed_at = ? WHERE id = ?",
            (status, now, interview_id),
        )
        conn.commit()

        report_link = f"{settings.base_url}/report?token={report_token}"
        await send_report_email(
            candidate_name=row["candidate_name"],
            admin_email=settings.admin_email,
            report_link=report_link,
            scores=scores,
        )
    finally:
        conn.close()


@router.post("/webhook/vapi")
async def vapi_webhook(payload: dict, background_tasks: BackgroundTasks):
    call = payload.get("call", {})
    call_id = call.get("id")

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("UPDATE interviews SET vapi_call_id = ? WHERE vapi_call_id IS NULL AND status = 'active'", (call_id,))
        conn.commit()
    finally:
        conn.close()

    background_tasks.add_task(process_interview, payload)
    return {"status": "received"}
