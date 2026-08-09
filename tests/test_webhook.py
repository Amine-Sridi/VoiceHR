import json
import os
from unittest.mock import patch, AsyncMock, MagicMock

import pytest

from backend.api.routes.webhook import process_interview
from tests.conftest import create_interview, create_report


@pytest.fixture
def mock_evaluate():
    with patch("backend.api.routes.webhook.evaluate") as mock:
        mock.return_value = {
            "overall_score": 72,
            "cefr_level": "B2",
            "confidence": "medium",
            "fluency_score": 70,
            "vocabulary_score": 75,
            "grammar_score": 68,
            "pronunciation_score": 74,
            "comprehension_score": 80,
            "strengths": [{"text": "Good fluency", "timestamp": "02:14"}],
            "concerns": [],
            "evidence": [],
            "candidate_speaking_time": 420,
            "word_count": 1200,
        }
        yield mock


@pytest.fixture
def mock_send_email():
    with patch("backend.api.routes.webhook.send_report_email") as mock:
        mock.return_value = True
        yield mock


@pytest.mark.asyncio
async def test_process_interview_normal_flow(client, db, mock_evaluate, mock_send_email):
    token = create_interview(db, token="test-token", status="active")
    db.execute("UPDATE interviews SET vapi_call_id = 'call-123' WHERE token = ?", (token,))
    db.commit()

    payload = {
        "call": {
            "id": "call-123",
            "transcript": [
                {"role": "assistant", "text": "Hello", "timestamp": 0},
                {"role": "user", "text": "Hi there", "timestamp": 5},
            ],
            "recordingUrl": None,
            "durationSeconds": 600,
            "endedReason": "customer-ended-call",
        }
    }

    await process_interview(payload)

    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    assert row["status"] == "completed"
    assert row["vapi_call_id"] == "call-123"

    recording = db.execute("SELECT * FROM recordings WHERE interview_id = ?", (row["id"],)).fetchone()
    assert recording is not None
    assert recording["transcript_path"] is not None

    report = db.execute("SELECT * FROM reports WHERE interview_id = ?", (row["id"],)).fetchone()
    assert report is not None
    assert report["overall_score"] == 72
    assert report["cefr_level"] == "B2"

    mock_send_email.assert_called_once()


@pytest.mark.asyncio
async def test_process_interview_inconclusive_short_duration(client, db, mock_evaluate, mock_send_email):
    token = create_interview(db, token="test-token", status="active")
    db.execute("UPDATE interviews SET vapi_call_id = 'call-123' WHERE token = ?", (token,))
    db.commit()

    payload = {
        "call": {
            "id": "call-123",
            "transcript": [],
            "recordingUrl": None,
            "durationSeconds": 120,
            "endedReason": "customer-ended-call",
        }
    }

    await process_interview(payload)

    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    assert row["status"] == "inconclusive"

    report = db.execute("SELECT * FROM reports WHERE interview_id = ?", (row["id"],)).fetchone()
    assert report["inconclusive"] == 1


@pytest.mark.asyncio
async def test_process_interview_retry_on_network_error(client, db, mock_evaluate, mock_send_email):
    token = create_interview(db, token="test-token", status="active", retry_count=0)
    db.execute("UPDATE interviews SET vapi_call_id = 'call-123' WHERE token = ?", (token,))
    db.commit()

    payload = {
        "call": {
            "id": "call-123",
            "transcript": [],
            "recordingUrl": None,
            "durationSeconds": 300,
            "endedReason": "vapi-error",
        }
    }

    await process_interview(payload)

    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    assert row["status"] == "pending"
    assert row["retry_count"] == 1

    report = db.execute("SELECT * FROM reports WHERE interview_id = ?", (row["id"],)).fetchone()
    assert report is None


@pytest.mark.asyncio
async def test_process_interview_no_retry_if_already_retried(client, db, mock_evaluate, mock_send_email):
    token = create_interview(db, token="test-token", status="active", retry_count=1)
    db.execute("UPDATE interviews SET vapi_call_id = 'call-123' WHERE token = ?", (token,))
    db.commit()

    payload = {
        "call": {
            "id": "call-123",
            "transcript": [],
            "recordingUrl": None,
            "durationSeconds": 300,
            "endedReason": "vapi-error",
        }
    }

    await process_interview(payload)

    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    assert row["status"] == "completed"
    assert row["retry_count"] == 1


@pytest.mark.asyncio
async def test_process_interview_unknown_call_id(client, db, mock_evaluate, mock_send_email):
    payload = {
        "call": {
            "id": "unknown-call",
            "transcript": [],
            "recordingUrl": None,
            "durationSeconds": 600,
            "endedReason": "customer-ended-call",
        }
    }

    await process_interview(payload)

    mock_evaluate.assert_not_called()
    mock_send_email.assert_not_called()


def test_webhook_endpoint(client, db):
    token = create_interview(db, token="test-token", status="active")

    response = client.post("/api/webhook/vapi", json={
        "call": {
            "id": "call-123",
            "status": "ended",
        }
    })

    assert response.status_code == 200
    assert response.json()["status"] == "received"

    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    assert row["vapi_call_id"] == "call-123"


def test_webhook_endpoint_empty_payload(client, db):
    response = client.post("/api/webhook/vapi", json={})
    assert response.status_code == 200
    assert response.json()["status"] == "received"
