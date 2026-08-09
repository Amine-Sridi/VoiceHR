import os
import tempfile
from unittest.mock import patch, AsyncMock, MagicMock

import pytest

from backend.services.vapi import get_call_details, download_recording


@pytest.mark.asyncio
async def test_get_call_details_success():
    mock_response = MagicMock()
    mock_response.json.return_value = {"id": "call-123", "status": "ended"}
    mock_response.raise_for_status = MagicMock()

    with patch("backend.services.vapi.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client_class.return_value.__aenter__.return_value = mock_client

        result = await get_call_details("call-123")

        assert result["id"] == "call-123"
        assert result["status"] == "ended"


@pytest.mark.asyncio
async def test_download_recording_success():
    mock_response = AsyncMock()
    mock_response.status_code = 200
    mock_response.content = b"fake audio data"

    with patch("backend.services.vapi.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client_class.return_value.__aenter__.return_value = mock_client

        with tempfile.NamedTemporaryFile(delete=False) as f:
            temp_path = f.name

        try:
            result = await download_recording("http://example.com/recording.webm", temp_path)

            assert result is True
            assert os.path.exists(temp_path)
            with open(temp_path, "rb") as f:
                assert f.read() == b"fake audio data"
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)


@pytest.mark.asyncio
async def test_download_recording_failure():
    mock_response = AsyncMock()
    mock_response.status_code = 404

    with patch("backend.services.vapi.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client_class.return_value.__aenter__.return_value = mock_client

        result = await download_recording("http://example.com/recording.webm", "/tmp/test.webm")

        assert result is False
