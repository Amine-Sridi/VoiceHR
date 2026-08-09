import httpx

from backend.core.config import settings


async def get_call_details(call_id: str) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"https://api.vapi.ai/call/{call_id}",
            headers={"Authorization": f"Bearer {settings.vapi_private_key}"},
        )
        resp.raise_for_status()
        return resp.json()


async def download_recording(recording_url: str, save_path: str) -> bool:
    async with httpx.AsyncClient() as client:
        resp = await client.get(recording_url, follow_redirects=True)
        if resp.status_code == 200:
            with open(save_path, "wb") as f:
                f.write(resp.content)
            return True
        return False
