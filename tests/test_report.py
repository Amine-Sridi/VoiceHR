import json
import os
import tempfile

import pytest

from tests.conftest import create_interview, create_report


def test_get_report_success(client, db):
    token = create_interview(db, token="test-token", name="John Doe", language="en")
    row = db.execute("SELECT id FROM interviews WHERE token = ?", (token,)).fetchone()
    report_token = create_report(db, row["id"], report_token="report-token", overall_score=72, cefr_level="B2")

    response = client.get(f"/api/report/{report_token}")
    assert response.status_code == 200
    data = response.json()
    assert data["candidate_name"] == "John Doe"
    assert data["language"] == "en"
    assert data["overall_score"] == 72
    assert data["cefr_level"] == "B2"
    assert data["confidence"] == "medium"
    assert data["inconclusive"] is False
    assert "dimensions" in data
    assert "strengths" in data
    assert "concerns" in data
    assert "evidence" in data
    assert "stats" in data


def test_get_report_not_found(client, db):
    response = client.get("/api/report/nonexistent-token")
    assert response.status_code == 404


def test_admin_reports_empty(client, db):
    response = client.get("/admin/reports")
    assert response.status_code == 200
    assert "Completed Interviews" in response.text


def test_admin_reports_with_data(client, db):
    token = create_interview(db, token="test-token", name="John Doe", status="completed")
    row = db.execute("SELECT id FROM interviews WHERE token = ?", (token,)).fetchone()
    create_report(db, row["id"], report_token="report-token")

    response = client.get("/admin/reports")
    assert response.status_code == 200
    assert "John Doe" in response.text
    assert "report-token" in response.text


def test_health_check(client, db):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["db"] == "connected"


def test_serve_recording(client, db):
    with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as f:
        f.write(b"fake audio data")
        temp_path = f.name

    try:
        filename = os.path.basename(temp_path)
        os.makedirs("storage/recordings", exist_ok=True)
        dest = os.path.join("storage/recordings", filename)
        with open(dest, "wb") as f:
            f.write(b"fake audio data")

        response = client.get(f"/recordings/{filename}")
        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/webm"
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        if os.path.exists(dest):
            os.unlink(dest)
