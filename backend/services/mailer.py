import httpx

from backend.core.config import settings


async def send_report_email(candidate_name: str, admin_email: str, report_link: str, scores: dict):
    payload = {
        "from": f"VoiceHR <onboarding@{settings.resend_api_key}>",
        "to": [admin_email],
        "subject": f"VoiceHR Report: {candidate_name}",
        "html": f"""
        <h2>Interview Report Ready</h2>
        <p><strong>Candidate:</strong> {candidate_name}</p>
        <p><strong>Overall Score:</strong> {scores.get('overall_score', 'N/A')}</p>
        <p><strong>CEFR Level:</strong> {scores.get('cefr_level', 'N/A')}</p>
        <p><a href="{report_link}">View Full Report</a></p>
        """,
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {settings.resend_api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        return resp.status_code == 200
