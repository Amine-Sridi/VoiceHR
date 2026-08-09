import json
import mimetypes

import httpx

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, HTMLResponse

from backend.api.deps import get_db

router = APIRouter()


@router.get("/api/report/{report_token}")
def get_report(report_token: str, db=Depends(get_db)):
    row = db.execute(
        """SELECT r.*, i.candidate_name, i.candidate_email, i.language, i.created_at as interview_date
           FROM reports r JOIN interviews i ON r.interview_id = i.id
           WHERE r.report_token = ?""",
        (report_token,),
    ).fetchone()

    if not row:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Report not found")

    return {
        "candidate_name": row["candidate_name"],
        "language": row["language"],
        "interview_date": row["interview_date"],
        "overall_score": row["overall_score"],
        "cefr_level": row["cefr_level"],
        "confidence": row["confidence"],
        "inconclusive": bool(row["inconclusive"]),
        "dimensions": {
            "fluency": row["fluency_score"],
            "vocabulary": row["vocabulary_score"],
            "grammar": row["grammar_score"],
            "pronunciation": row["pronunciation_score"],
            "comprehension": row["comprehension_score"],
        },
        "strengths": json.loads(row["strengths"]) if row["strengths"] else [],
        "concerns": json.loads(row["concerns"]) if row["concerns"] else [],
        "evidence": json.loads(row["evidence"]) if row["evidence"] else [],
        "stats": {
            "candidate_speaking_time": row["candidate_speaking_time"],
            "word_count": row["word_count"],
        },
        "interview_id": row["interview_id"],
    }


@router.get("/recordings/{filename}")
async def serve_recording(filename: str):
    path = f"storage/recordings/{filename}"
    media_type = "audio/webm" if filename.lower().endswith(".webm") else (mimetypes.guess_type(filename)[0] or "audio/wav")
    return FileResponse(path, media_type=media_type)


@router.get("/admin/reports", response_class=HTMLResponse)
def admin_reports(db=Depends(get_db)):
    rows = db.execute(
        """SELECT i.candidate_name, i.candidate_email, i.language, i.status, i.created_at,
                  r.report_token, r.overall_score, r.cefr_level
           FROM interviews i LEFT JOIN reports r ON i.id = r.interview_id
           WHERE i.status IN ('completed', 'inconclusive')
           ORDER BY i.created_at DESC"""
    ).fetchall()

    html = "<html><head><title>VoiceHR Reports</title></head><body>"
    html += "<h1>Completed Interviews</h1><table border='1' cellpadding='8'>"
    html += "<tr><th>Candidate</th><th>Email</th><th>Language</th><th>Status</th><th>Score</th><th>CEFR</th><th>Report Link</th></tr>"
    for row in rows:
        link = f"/report?token={row['report_token']}" if row["report_token"] else "N/A"
        html += f"<tr><td>{row['candidate_name']}</td><td>{row['candidate_email']}</td><td>{row['language']}</td>"
        html += f"<td>{row['status']}</td><td>{row['overall_score'] or 'N/A'}</td><td>{row['cefr_level'] or 'N/A'}</td>"
        html += f"<td><a href='{link}'>View Report</a></td></tr>"
    html += "</table></body></html>"
    return html


@router.get("/health")
def health(db=Depends(get_db)):
    db.execute("SELECT 1")
    from backend.core.config import settings

    try:
        ollama_url = getattr(settings, "ollama_base_url", "http://localhost:11434")
        response = httpx.get(f"{ollama_url.rstrip('/')}/api/tags", timeout=0.5)
        ollama = response.status_code == 200
    except Exception:
        ollama = False
    return {"status": "ok", "db": "connected", "ollama": ollama}
