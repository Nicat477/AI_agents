import asyncio
import os
import httpx
from dotenv import load_dotenv

load_dotenv()

DSN = os.getenv("UNIPILE_DSN")
API_KEY = os.getenv("UNIPILE_API_KEY")
BASE_URL = f"https://{DSN}/api/v1"
HEADERS = {"X-API-KEY": API_KEY, "accept": "application/json"}


async def main():
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{BASE_URL}/accounts", headers=HEADERS)
    print(f"Status: {resp.status_code}")
    print(resp.text)


if __name__ == "__main__":
    asyncio.run(main())