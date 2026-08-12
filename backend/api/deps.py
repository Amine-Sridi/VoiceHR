import sqlite3
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException

from backend.database import DB_PATH


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def validate_interview_token(token: str, db=Depends(get_db)):
    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Invalid token")
    if row["expires_at"] < datetime.utcnow().isoformat():
        raise HTTPException(status_code=410, detail="Link expired")
    if row["status"] != "pending":
        raise HTTPException(status_code=409, detail="Interview already completed or active")
    return row


def validate_interview_start(token: str, db=Depends(get_db)):
    """Validate a start request and recover sessions abandoned before connect."""
    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Invalid token")
    if row["expires_at"] < datetime.utcnow().isoformat():
        raise HTTPException(status_code=410, detail="Link expired")

    if row["status"] == "active" and row["started_at"]:
        try:
            started_at = datetime.fromisoformat(row["started_at"])
            if datetime.utcnow() - started_at > timedelta(seconds=30):
                db.execute(
                    "UPDATE interviews SET status = 'pending' WHERE token = ? AND status = 'active'",
                    (token,),
                )
                db.commit()
                row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
        except ValueError:
            pass

    if row["status"] != "pending":
        raise HTTPException(status_code=409, detail="Interview already completed or active")
    return row
