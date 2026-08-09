import sqlite3

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

import backend.database as database
from backend.services.agent import run_sarah_pipeline
from backend.services.processing import process_interview

router = APIRouter()


@router.websocket("/ws/interview/{token}")
async def interview_session(websocket: WebSocket, token: str):
    await websocket.accept()
    conn = sqlite3.connect(database.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
        if not row or row["status"] != "active":
            await websocket.close(code=1008)
            return

        audio_path = f"storage/recordings/{row['id']}.wav"
        transcript, duration = await run_sarah_pipeline(websocket, token, row["language"], audio_path)
        await process_interview(token, transcript, audio_path, duration)
    except WebSocketDisconnect:
        conn.execute(
            "UPDATE interviews SET status = 'pending', retry_count = retry_count + 1 "
            "WHERE token = ? AND retry_count < 1 AND status = 'active'",
            (token,),
        )
        conn.commit()
    except ConnectionError:
        conn.execute(
            "UPDATE interviews SET status = 'pending', retry_count = retry_count + 1 "
            "WHERE token = ? AND retry_count < 1 AND status = 'active'",
            (token,),
        )
        conn.commit()
    finally:
        conn.close()
