from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field

from backend.api.deps import get_db
from backend.core.config import settings
from backend.core.security import generate_token

router = APIRouter()


class InviteRequest(BaseModel):
    candidate_name: str = Field(min_length=2, max_length=100)
    candidate_email: EmailStr
    language: Literal["en", "fr"]


@router.post("/invite")
def create_invite(payload: InviteRequest, db=Depends(get_db)):
    token = generate_token()
    now = datetime.utcnow()
    expires_at = now + timedelta(days=7)

    db.execute(
        """INSERT INTO interviews (token, candidate_name, candidate_email, language, status, created_at, expires_at)
           VALUES (?, ?, ?, ?, 'pending', ?, ?)""",
        (token, payload.candidate_name, payload.candidate_email, payload.language, now.isoformat(), expires_at.isoformat()),
    )
    db.commit()

    link = f"{settings.base_url}/interview?token={token}"
    return {"link": link, "expires_at": expires_at.isoformat()}
