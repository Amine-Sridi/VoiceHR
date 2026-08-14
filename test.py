import asyncio
from google import genai
from google.genai import types

async def test():
    client = genai.Client(api_key="AQ.Ab8RN6LQ_duZaJ7PMhSLuOErF1lmGEeOkecSMMfPKLo1ALafxQ")
    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        history_config=types.HistoryConfig(initial_history_in_client_content=True),
    )
    async with client.aio.live.connect(
        model="gemini-3.1-flash-live-preview",
        config=config,
    ) as session:
        print("connected")
        await session.send_client_content(
            turns=[types.Content(
                role="user",
                parts=[types.Part(text="Say hello.")],
            )],
            turn_complete=True,
        )
        print("content sent, waiting for response...")
        async for response in session.receive():
            print("GOT RESPONSE:", response)
            if getattr(getattr(response, "server_content", None), "turn_complete", False):
                break

asyncio.run(test())