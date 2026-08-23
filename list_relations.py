import asyncio
import os
import httpx
from dotenv import load_dotenv

load_dotenv()

DSN = os.getenv("UNIPILE_DSN")
API_KEY = os.getenv("UNIPILE_API_KEY")
ACCOUNT_ID = os.getenv("UNIPILE_ACCOUNT_ID")
BASE_URL = f"https://{DSN}/api/v1"
HEADERS = {"X-API-KEY": API_KEY, "accept": "application/json"}


async def main():
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{BASE_URL}/users/relations",
            headers=HEADERS,
            params={"account_id": ACCOUNT_ID},
        )
    print(f"Status: {resp.status_code}")
    print(resp.text[:3000])


if __name__ == "__main__":
    asyncio.run(main())