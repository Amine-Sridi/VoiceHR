import asyncio
from unittest.mock import patch, AsyncMock

import pytest

from backend.services.mailer import send_report_email


@pytest.mark.asyncio
async def test_send_report_email_success():
    mock_response = AsyncMock()
    mock_response.status_code = 200

    with patch("backend.services.mailer.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_response)
        mock_client_class.return_value.__aenter__.return_value = mock_client

        result = await send_report_email(
            candidate_name="John Doe",
            admin_email="admin@test.com",
            report_link="http://test.com/report",
            scores={"overall_score": 72, "cefr_level": "B2"},
        )

        assert result is True


@pytest.mark.asyncio
async def test_send_report_email_failure():
    mock_response = AsyncMock()
    mock_response.status_code = 500

    with patch("backend.services.mailer.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_response)
        mock_client_class.return_value.__aenter__.return_value = mock_client

        result = await send_report_email(
            candidate_name="John Doe",
            admin_email="admin@test.com",
            report_link="http://test.com/report",
            scores={"overall_score": 72, "cefr_level": "B2"},
        )

        assert result is False


@pytest.mark.asyncio
async def test_send_report_email_times_out():
    async def slow_post(*args, **kwargs):
        await asyncio.sleep(0.05)

    with patch("backend.services.mailer.settings.report_email_timeout_seconds", 0.001), \
         patch("backend.services.mailer.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client.post = slow_post
        mock_client_class.return_value.__aenter__.return_value = mock_client

        result = await send_report_email(
            candidate_name="John Doe",
            admin_email="admin@test.com",
            report_link="http://test.com/report",
            scores={"overall_score": 72, "cefr_level": "B2"},
        )

    assert result is False
