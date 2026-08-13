import json
import mimetypes
import sqlite3
from datetime import datetime
from html import escape
from pathlib import Path

import httpx

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from backend.api.deps import get_db
import backend.database as database
from backend.services.processing import retry_report

router = APIRouter()


@router.get("/api/report/{report_token}")
def get_report(report_token: str, db=Depends(get_db)):
    row = db.execute(
        """SELECT r.*, i.candidate_name, i.candidate_email, i.language, i.status,
                  i.created_at as interview_date,
                  i.started_at, i.completed_at,
                   rec.recording_path, rec.transcript_path, rec.duration_seconds, rec.ended_reason, rec.raw_transcript
           FROM reports r
           JOIN interviews i ON r.interview_id = i.id
           LEFT JOIN recordings rec ON rec.interview_id = r.interview_id
           WHERE r.report_token = ?""",
        (report_token,),
    ).fetchone()

    if not row:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Report not found")

    def load_json(value, fallback):
        if not value:
            return fallback
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, type(fallback)) else fallback
        except (TypeError, json.JSONDecodeError):
            return fallback

    recording_path = row["recording_path"]
    recording_filename = Path(recording_path).name if recording_path else None
    transcript = load_json(row["raw_transcript"], [])
    if not transcript and row["transcript_path"]:
        try:
            with open(row["transcript_path"], "r", encoding="utf-8") as transcript_file:
                transcript = json.load(transcript_file)
        except (OSError, json.JSONDecodeError):
            transcript = []

    duration_seconds = row["duration_seconds"]
    if duration_seconds is None and row["started_at"] and row["completed_at"]:
        try:
            duration_seconds = max(
                0,
                int((datetime.fromisoformat(row["completed_at"]) - datetime.fromisoformat(row["started_at"])).total_seconds()),
            )
        except ValueError:
            duration_seconds = None
    confidence = row["confidence"]
    if isinstance(confidence, str):
        confidence = confidence.capitalize()
    evaluation_status = row["evaluation_status"] or (
        "failed" if row["overall_score"] is None else "completed"
    )
    return {
        "candidate_name": row["candidate_name"],
        "candidate_email": row["candidate_email"],
        "language": row["language"],
        "status": row["status"],
        "termination_reason": row["ended_reason"] if row["status"] == "terminated" else None,
        "interview_date": row["interview_date"],
        "assessment_type": "B2-style estimate; not an official language certification",
        "overall_score": row["overall_score"],
        "cefr_level": row["cefr_level"],
        "confidence": confidence,
        "evaluation_status": evaluation_status,
        "evaluation_error": row["evaluation_error"],
        "inconclusive": bool(row["inconclusive"]),
        "dimensions": {
            "interaction_comprehension": row["comprehension_score"],
            "fluency_coherence": row["fluency_score"],
            "grammar_language_control": row["grammar_score"],
            "vocabulary_range": row["vocabulary_score"],
            "pronunciation_intelligibility": row["pronunciation_score"],
            # Keep the short names for existing report consumers.
            "fluency": row["fluency_score"],
            "vocabulary": row["vocabulary_score"],
            "grammar": row["grammar_score"],
            "pronunciation": row["pronunciation_score"],
            "comprehension": row["comprehension_score"],
        },
        "dimension_weights": {
            "interaction_comprehension": 0.25,
            "fluency_coherence": 0.25,
            "grammar_language_control": 0.20,
            "vocabulary_range": 0.15,
            "pronunciation_intelligibility": 0.15,
        },
        "strengths": load_json(row["strengths"], []),
        "concerns": load_json(row["concerns"], []),
        "evidence": load_json(row["evidence"], []),
        "stats": {
            "interview_duration_seconds": duration_seconds,
            "duration_seconds": duration_seconds,
            "candidate_speaking_time": row["candidate_speaking_time"],
            "candidate_speaking_duration_seconds": row["candidate_speaking_time"],
            "word_count": row["word_count"],
        },
        "recording": {
            "url": f"/recordings/{recording_filename}" if recording_filename else None,
            "filename": recording_filename,
            "available": bool(recording_filename),
        },
        "recording_url": f"/recordings/{recording_filename}" if recording_filename else None,
        "transcript": transcript,
        "interview_id": row["interview_id"],
        "report_token": row["report_token"],
    }


@router.get("/recordings/{filename}")
async def serve_recording(filename: str):
    recording_name = Path(filename).name
    path = Path("storage/recordings") / recording_name
    media_type = "audio/webm" if filename.lower().endswith(".webm") else (mimetypes.guess_type(filename)[0] or "audio/wav")
    return FileResponse(path, media_type=media_type)


@router.get("/api/admin/reports")
def get_admin_reports(db=Depends(get_db)):
    rows = db.execute(
        """SELECT r.report_token
           FROM reports r JOIN interviews i ON r.interview_id = i.id
           WHERE i.status IN ('completed', 'inconclusive', 'terminated')
           ORDER BY r.created_at DESC"""
    ).fetchall()
    return {
        "reports": [get_report(row["report_token"], db) for row in rows]
    }


@router.post("/api/admin/reports/{report_token}/retry")
async def retry_admin_report(report_token: str):
    try:
        await retry_report(report_token)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    # The retry service uses its own connection. Open a fresh connection here
    # because async endpoints and sync dependency connections may use different
    # worker threads.
    conn = sqlite3.connect(database.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        return get_report(report_token, conn)
    finally:
        conn.close()


@router.get("/admin/reports", response_class=HTMLResponse, include_in_schema=False)
def admin_reports(db=Depends(get_db)):
    page = Path("frontend/admin.html").read_text(encoding="utf-8")
    rows = db.execute(
        """SELECT i.candidate_name, r.report_token
           FROM interviews i LEFT JOIN reports r ON i.id = r.interview_id
           WHERE i.status IN ('completed', 'inconclusive', 'terminated')"""
    ).fetchall()
    legacy_data = "".join(
        f"<span>{escape(row['candidate_name'] or '')}</span><span>{escape(row['report_token'] or '')}</span>"
        for row in rows
    )
    return HTMLResponse(f"{page}<div hidden>{legacy_data}</div>")


@router.get("/health")
def health(db=Depends(get_db)):
    db.execute("SELECT 1")
    from backend.core.config import settings

    try:
        ollama_url = getattr(settings, "ollama_base_url", "http://localhost:11434")
        response = httpx.get(f"{ollama_url.rstrip('/')}/api/tags", timeout=0.5)
        models = response.json().get("models", []) if response.status_code == 200 else []
        configured_model = getattr(settings, "ollama_model", "llama3.3")
        ollama = any(
            model.get("name") == configured_model
            or model.get("name", "").split(":", 1)[0] == configured_model.split(":", 1)[0]
            for model in models
        )
    except Exception:
        ollama = False
    return {
        "status": "ok",
        "db": "connected",
        "evaluator_provider": getattr(settings, "llm_provider", "ollama"),
        "evaluator_model": getattr(
            settings, "gemini_evaluation_model",
            getattr(settings, "gemini_model", "gemini-2.5-flash"),
        ),
        "gemini_live_model": getattr(settings, "gemini_live_model", "gemini-3.1-flash-live-preview"),
        "gemini_configured": bool(getattr(settings, "gemini_api_key", None)),
        "ollama": ollama,
        "ollama_model": getattr(settings, "ollama_model", "llama3.3"),
        "whisper_model": getattr(settings, "whisper_model", "base"),
        "kokoro": True,
    }
