from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.deps import get_db, validate_interview_start, validate_interview_token
from backend.core.config import settings
from backend.services.agent import prepare_language

router = APIRouter()


@router.get("/interview/{token}")
def get_interview(token: str, row=Depends(validate_interview_token)):
    return {"candidate_name": row["candidate_name"], "language": row["language"]}


@router.post("/interview/{token}/start")
def start_interview(request: Request, token: str, row=Depends(validate_interview_start), db=Depends(get_db)):
    db.execute(
        "UPDATE interviews SET status = 'active', started_at = ? "
        "WHERE token = ? AND status = 'pending'",
        (datetime.utcnow().isoformat(), token),
    )
    if db.execute("SELECT changes()").fetchone()[0] != 1:
        raise HTTPException(status_code=409, detail="Interview already completed or active")
    db.commit()

    live_enabled = bool(getattr(settings, "gemini_live_enabled", False) and getattr(settings, "gemini_api_key", None))
    websocket_scheme = "wss" if request.url.scheme == "https" else "ws"
    response = {
        "ws_url": f"{websocket_scheme}://{request.url.netloc}/ws/interview/{token}",
        "live_audio": live_enabled,
    }
    # Keep production Vapi clients functional while the local WebSocket stack
    # is being adopted. The local frontend only consumes ws_url.
    if settings.vapi_public_key and (settings.vapi_assistant_en or settings.vapi_assistant_fr):
        response.update({
            "assistant_id": settings.vapi_assistant_en if row["language"] == "en" else settings.vapi_assistant_fr,
            "public_key": settings.vapi_public_key,
        })
    return response


@router.post("/interview/{token}/prepare")
async def prepare_interview(token: str, row=Depends(validate_interview_token)):
    if getattr(settings, "gemini_live_enabled", False) and getattr(settings, "gemini_api_key", None):
        return {"status": "ready", "language": row["language"], "live": True}
    try:
        await prepare_language(row["language"])
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Sarah is not ready: {exc}") from exc
    return {"status": "ready", "language": row["language"]}


@router.post("/interview/{token}/complete")
def complete_interview(token: str, db=Depends(get_db)):
    row = db.execute("SELECT status FROM interviews WHERE token = ?", (token,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Invalid token")
    if row["status"] not in ("active", "completed", "inconclusive"):
        raise HTTPException(status_code=409, detail="Interview has not started")

    if row["status"] == "completed":
        return {"status": "completed"}

    db.execute(
        "UPDATE interviews SET status = 'completed', completed_at = ? WHERE token = ?",
        (datetime.utcnow().isoformat(), token),
    )
    db.commit()
    return {"status": "completed"}
