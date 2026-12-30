import asyncio
import httpx
import os
from dotenv import load_dotenv

load_dotenv()
DSN = os.getenv("UNIPILE_DSN")
API_KEY = os.getenv("UNIPILE_API_KEY")
ACCOUNT_ID = os.getenv("UNIPILE_ACCOUNT_ID")


async def main():
    ngrok_url = input("ngrok URL-inizi yapışdırın (https://xxxx.ngrok-free.app): ").strip()

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"https://{DSN}/api/v1/webhooks",
            headers={"X-API-KEY": API_KEY, "content-type": "application/json"},
            json={
                "source": "messaging",
                "account_id": ACCOUNT_ID,
                "request_url": f"{ngrok_url}/linkedin-inbound",
                "name": "ProLog yeni mesaj",
                "headers": [{"key": "Content-Type", "value": "application/json"}],
            },
        )
    print(f"Status: {resp.status_code}")
    print(resp.text)


if __name__ == "__main__":
    asyncio.run(main())