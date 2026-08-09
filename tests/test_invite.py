from datetime import datetime, timedelta
from tests.conftest import create_interview


def test_create_invite_en(client, db):
    response = client.post("/api/invite", json={
        "candidate_name": "Alice Martin",
        "candidate_email": "alice@example.com",
        "language": "en"
    })
    assert response.status_code == 200
    data = response.json()
    assert "link" in data
    assert "expires_at" in data
    assert data["link"].startswith("http://testserver/interview?token=")

    row = db.execute("SELECT * FROM interviews WHERE candidate_email = ?", ("alice@example.com",)).fetchone()
    assert row is not None
    assert row["candidate_name"] == "Alice Martin"
    assert row["language"] == "en"
    assert row["status"] == "pending"


def test_create_invite_fr(client, db):
    response = client.post("/api/invite", json={
        "candidate_name": "Jean Dupont",
        "candidate_email": "jean@example.com",
        "language": "fr"
    })
    assert response.status_code == 200
    data = response.json()
    assert "link" in data

    row = db.execute("SELECT * FROM interviews WHERE candidate_email = ?", ("jean@example.com",)).fetchone()
    assert row is not None
    assert row["language"] == "fr"


def test_create_invite_name_too_short(client, db):
    response = client.post("/api/invite", json={
        "candidate_name": "A",
        "candidate_email": "test@example.com",
        "language": "en"
    })
    assert response.status_code == 422


def test_create_invite_invalid_email(client, db):
    response = client.post("/api/invite", json={
        "candidate_name": "Test User",
        "candidate_email": "not-an-email",
        "language": "en"
    })
    assert response.status_code == 422


def test_create_invite_invalid_language(client, db):
    response = client.post("/api/invite", json={
        "candidate_name": "Test User",
        "candidate_email": "test@example.com",
        "language": "es"
    })
    assert response.status_code == 422


def test_create_invite_missing_fields(client, db):
    response = client.post("/api/invite", json={})
    assert response.status_code == 422


def test_create_invite_generates_unique_tokens(client, db):
    response1 = client.post("/api/invite", json={
        "candidate_name": "User One",
        "candidate_email": "user1@example.com",
        "language": "en"
    })
    response2 = client.post("/api/invite", json={
        "candidate_name": "User Two",
        "candidate_email": "user2@example.com",
        "language": "en"
    })

    token1 = response1.json()["link"].split("token=")[1]
    token2 = response2.json()["link"].split("token=")[1]
    assert token1 != token2


def test_create_invite_expires_in_7_days(client, db):
    response = client.post("/api/invite", json={
        "candidate_name": "Test User",
        "candidate_email": "test@example.com",
        "language": "en"
    })
    expires_at = datetime.fromisoformat(response.json()["expires_at"])
    now = datetime.utcnow()
    delta = expires_at - now
    assert timedelta(days=6, hours=23) < delta < timedelta(days=7, minutes=1)
