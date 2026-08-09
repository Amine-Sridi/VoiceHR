import json
from datetime import datetime
from unittest.mock import patch, AsyncMock

import pytest

from tests.conftest import create_interview


def test_full_interview_flow(client, db):
    response = client.post("/api/invite", json={
        "candidate_name": "Alice Martin",
        "candidate_email": "alice@example.com",
        "language": "en"
    })
    assert response.status_code == 200
    invite_data = response.json()
    token = invite_data["link"].split("token=")[1]

    response = client.get(f"/api/interview/{token}")
    assert response.status_code == 200
    interview_data = response.json()
    assert interview_data["candidate_name"] == "Alice Martin"
    assert interview_data["language"] == "en"

    response = client.post(f"/api/interview/{token}/start")
    assert response.status_code == 200
    start_data = response.json()
    assert start_data["assistant_id"] == "test_assistant_en"
    assert start_data["public_key"] == "test_public_key"

    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    assert row["status"] == "active"

    call_id = "call-integration-test"
    db.execute("UPDATE interviews SET vapi_call_id = ? WHERE token = ?", (call_id, token))
    db.commit()

    with patch("backend.api.routes.webhook.evaluate") as mock_evaluate, \
         patch("backend.api.routes.webhook.send_report_email") as mock_send_email:

        mock_evaluate.return_value = {
            "overall_score": 78,
            "cefr_level": "B2",
            "confidence": "high",
            "fluency_score": 80,
            "vocabulary_score": 75,
            "grammar_score": 72,
            "pronunciation_score": 82,
            "comprehension_score": 85,
            "strengths": [{"text": "Excellent fluency", "timestamp": "03:15"}],
            "concerns": [],
            "evidence": [{"timestamp": "03:15", "quote": "I managed the project", "dimension": "Fluency", "note": "Strong"}],
            "candidate_speaking_time": 480,
            "word_count": 1500,
        }
        mock_send_email.return_value = True

        from backend.api.routes.webhook import process_interview
        import asyncio

        payload = {
            "call": {
                "id": call_id,
                "transcript": [
                    {"role": "assistant", "text": "Hello Alice", "timestamp": 0},
                    {"role": "user", "text": "Hi Sarah", "timestamp": 5},
                ],
                "recordingUrl": None,
                "durationSeconds": 650,
                "endedReason": "customer-ended-call",
            }
        }

        asyncio.run(process_interview(payload))

    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    assert row["status"] == "completed"
    assert row["completed_at"] is not None

    report = db.execute("SELECT * FROM reports WHERE interview_id = ?", (row["id"],)).fetchone()
    assert report is not None
    report_token = report["report_token"]

    response = client.get(f"/api/report/{report_token}")
    assert response.status_code == 200
    report_data = response.json()
    assert report_data["candidate_name"] == "Alice Martin"
    assert report_data["overall_score"] == 78
    assert report_data["cefr_level"] == "B2"
    assert report_data["confidence"] == "high"
    assert report_data["inconclusive"] is False
    assert report_data["dimensions"]["fluency"] == 80
    assert len(report_data["strengths"]) == 1
    assert report_data["stats"]["word_count"] == 1500

    mock_send_email.assert_called_once()
    call_args = mock_send_email.call_args
    assert call_args.kwargs["candidate_name"] == "Alice Martin"
    assert call_args.kwargs["admin_email"] == "admin@test.com"


def test_expired_link_blocked(client, db):
    from datetime import timedelta
    expired = (datetime.utcnow() - timedelta(days=1)).isoformat()
    token = create_interview(db, token="expired-token", expires_at=expired)

    response = client.get(f"/api/interview/{token}")
    assert response.status_code == 410

    response = client.post(f"/api/interview/{token}/start")
    assert response.status_code == 410


def test_completed_link_blocked(client, db):
    token = create_interview(db, token="completed-token", status="completed")

    response = client.get(f"/api/interview/{token}")
    assert response.status_code == 409

    response = client.post(f"/api/interview/{token}/start")
    assert response.status_code == 409


def test_invalid_link_blocked(client, db):
    response = client.get("/api/interview/invalid-token")
    assert response.status_code == 404

    response = client.post("/api/interview/invalid-token/start")
    assert response.status_code == 404


def test_admin_can_generate_multiple_links(client, db):
    for i in range(5):
        response = client.post("/api/invite", json={
            "candidate_name": f"User {i}",
            "candidate_email": f"user{i}@example.com",
            "language": "en" if i % 2 == 0 else "fr"
        })
        assert response.status_code == 200

    rows = db.execute("SELECT * FROM interviews").fetchall()
    assert len(rows) == 5


def test_inconclusive_interview_flow(client, db):
    response = client.post("/api/invite", json={
        "candidate_name": "Bob Test",
        "candidate_email": "bob@example.com",
        "language": "en"
    })
    token = response.json()["link"].split("token=")[1]

    client.get(f"/api/interview/{token}")
    client.post(f"/api/interview/{token}/start")

    call_id = "call-inconclusive"
    db.execute("UPDATE interviews SET vapi_call_id = ? WHERE token = ?", (call_id, token))
    db.commit()

    with patch("backend.api.routes.webhook.evaluate") as mock_evaluate, \
         patch("backend.api.routes.webhook.send_report_email") as mock_send_email:

        mock_evaluate.return_value = {
            "overall_score": 25,
            "cefr_level": "A2",
            "confidence": "low",
            "fluency_score": 20,
            "vocabulary_score": 30,
            "grammar_score": 25,
            "pronunciation_score": 28,
            "comprehension_score": 35,
            "strengths": [],
            "concerns": [{"text": "Too short", "timestamp": "00:00"}],
            "evidence": [],
            "candidate_speaking_time": 90,
            "word_count": 150,
        }
        mock_send_email.return_value = True

        from backend.api.routes.webhook import process_interview
        import asyncio

        payload = {
            "call": {
                "id": call_id,
                "transcript": [],
                "recordingUrl": None,
                "durationSeconds": 120,
                "endedReason": "customer-ended-call",
            }
        }

        asyncio.run(process_interview(payload))

    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    assert row["status"] == "inconclusive"

    report = db.execute("SELECT * FROM reports WHERE interview_id = ?", (row["id"],)).fetchone()
    assert report["inconclusive"] == 1
