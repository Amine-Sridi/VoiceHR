import json
import os
import sqlite3
from datetime import datetime

from backend.core.config import settings
from backend.core.security import generate_report_token
import backend.database as database
from backend.services.evaluator import evaluate
from backend.services.mailer import send_report_email


async def process_interview(token: str, transcript: list[dict], audio_path: str | None,
                            duration_seconds: float, ended_reason: str = "completed"):
    conn = sqlite3.connect(database.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
        if not row or row["status"] not in ("active", "pending"):
            return

        interview_id = row["id"]
        inconclusive = duration_seconds < 300 or sum(1 for turn in transcript if turn.get("role") == "user") < 3
        os.makedirs("storage/transcripts", exist_ok=True)
        transcript_path = f"storage/transcripts/{interview_id}.json"
        with open(transcript_path, "w", encoding="utf-8") as transcript_file:
            json.dump(transcript, transcript_file, ensure_ascii=False)

        scores = await evaluate(transcript, language=row["language"], inconclusive=inconclusive)
        report_token = generate_report_token()
        now = datetime.utcnow().isoformat()
        status = "inconclusive" if inconclusive else "completed"

        conn.execute(
            """INSERT INTO reports (interview_id, report_token, overall_score, cefr_level, confidence,
               inconclusive, fluency_score, vocabulary_score, grammar_score, pronunciation_score,
               comprehension_score, strengths, concerns, evidence, candidate_speaking_time,
               word_count, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (interview_id, report_token, scores.get("overall_score"), scores.get("cefr_level"),
             scores.get("confidence"), int(inconclusive), scores.get("fluency_score"),
             scores.get("vocabulary_score"), scores.get("grammar_score"), scores.get("pronunciation_score"),
             scores.get("comprehension_score"), json.dumps(scores.get("strengths", [])),
             json.dumps(scores.get("concerns", [])), json.dumps(scores.get("evidence", [])),
             scores.get("candidate_speaking_time"), scores.get("word_count"), now),
        )
        conn.execute(
            """INSERT INTO recordings (interview_id, recording_path, transcript_path, duration_seconds,
               ended_reason, raw_transcript) VALUES (?, ?, ?, ?, ?, ?)""",
            (interview_id, audio_path, transcript_path, int(duration_seconds), ended_reason, json.dumps(transcript)),
        )
        conn.execute("UPDATE interviews SET status = ?, completed_at = ? WHERE id = ?", (status, now, interview_id))
        conn.commit()

        if settings.resend_api_key and settings.admin_email:
            await send_report_email(
                candidate_name=row["candidate_name"],
                admin_email=settings.admin_email,
                report_link=f"{settings.base_url}/report?token={report_token}",
                scores=scores,
            )
    finally:
        conn.close()
