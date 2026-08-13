from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

from tests.conftest import create_interview


def test_get_interview_success(client, db):
    token = create_interview(db, token="test-token", name="John Doe", language="en")
    response = client.get(f"/api/interview/{token}")
    assert response.status_code == 200
    data = response.json()
    assert data["candidate_name"] == "John Doe"
    assert data["language"] == "en"


def test_get_interview_invalid_token(client, db):
    response = client.get("/api/interview/invalid-token")
    assert response.status_code == 404


def test_get_interview_expired(client, db):
    expired = (datetime.utcnow() - timedelta(days=1)).isoformat()
    token = create_interview(db, token="expired-token", expires_at=expired)
    response = client.get(f"/api/interview/{token}")
    assert response.status_code == 410


def test_get_interview_completed(client, db):
    token = create_interview(db, token="completed-token", status="completed")
    response = client.get(f"/api/interview/{token}")
    assert response.status_code == 409


def test_start_interview_en(client, db):
    token = create_interview(db, token="test-token", language="en")
    response = client.post(f"/api/interview/{token}/start")
    assert response.status_code == 200
    data = response.json()
    assert data["assistant_id"] == "test_assistant_en"
    assert data["public_key"] == "test_public_key"
    assert data["ws_url"] == "ws://testserver/ws/interview/test-token"

    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    assert row["status"] == "active"
    assert row["started_at"] is not None


def test_start_interview_fr(client, db):
    token = create_interview(db, token="test-token", language="fr")
    response = client.post(f"/api/interview/{token}/start")
    assert response.status_code == 200
    data = response.json()
    assert data["assistant_id"] == "test_assistant_fr"


def test_prepare_interview_warms_selected_language(client, db):
    token = create_interview(db, token="prepare-token", language="fr")
    with patch("backend.api.routes.interview.prepare_language", new=AsyncMock()) as prepare:
        response = client.post(f"/api/interview/{token}/prepare")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "language": "fr"}
    prepare.assert_awaited_once_with("fr")


def test_start_interview_invalid_token(client, db):
    response = client.post("/api/interview/invalid-token/start")
    assert response.status_code == 404


def test_start_interview_expired(client, db):
    expired = (datetime.utcnow() - timedelta(days=1)).isoformat()
    token = create_interview(db, token="expired-token", expires_at=expired)
    response = client.post(f"/api/interview/{token}/start")
    assert response.status_code == 410


def test_start_interview_already_active(client, db):
    token = create_interview(db, token="active-token", status="active")
    response = client.post(f"/api/interview/{token}/start")
    assert response.status_code == 409


def test_start_interview_recovers_stale_active_session(client, db):
    token = create_interview(db, token="stale-token", status="active")
    db.execute(
        "UPDATE interviews SET started_at = ? WHERE token = ?",
        ((datetime.utcnow() - timedelta(minutes=2)).isoformat(), token),
    )
    db.commit()

    response = client.post(f"/api/interview/{token}/start")
    assert response.status_code == 200
    assert db.execute(
        "SELECT status FROM interviews WHERE token = ?", (token,)
    ).fetchone()["status"] == "active"


def test_complete_interview(client, db):
    token = create_interview(db, token="test-token", status="active")
    response = client.post(f"/api/interview/{token}/complete")
    assert response.status_code == 200
    assert response.json()["status"] == "completed"

    row = db.execute("SELECT * FROM interviews WHERE token = ?", (token,)).fetchone()
    assert row["completed_at"] is not None


def test_complete_interview_invalid_token(client, db):
    response = client.post("/api/interview/invalid-token/complete")
    assert response.status_code == 404


def test_complete_interview_not_started(client, db):
    token = create_interview(db, token="pending-token")
    response = client.post(f"/api/interview/{token}/complete")
    assert response.status_code == 409


def test_complete_interview_is_idempotent(client, db):
    token = create_interview(db, token="completed-token", status="completed")
    response = client.post(f"/api/interview/{token}/complete")
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
