import os
import asyncio
import httpx
from dotenv import load_dotenv

load_dotenv()

UNIPILE_DSN = os.getenv("UNIPILE_DSN")
UNIPILE_API_KEY = os.getenv("UNIPILE_API_KEY")
UNIPILE_ACCOUNT_ID = os.getenv("UNIPILE_ACCOUNT_ID")

BASE_URL = f"https://{UNIPILE_DSN}/api/v1"
HEADERS = {"X-API-KEY": UNIPILE_API_KEY, "accept": "application/json"}


async def main():
    print("DSN:", UNIPILE_DSN)
    print("ACCOUNT_ID:", UNIPILE_ACCOUNT_ID)
    print()

    identifier = "nicatrzazade"
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            f"{BASE_URL}/users/{identifier}",
            headers=HEADERS,
            params={"account_id": UNIPILE_ACCOUNT_ID},
        )
    print("GET /users/{id} status:", resp.status_code)
    print(resp.text)
    print()

    async with httpx.AsyncClient(timeout=15) as client:
        resp2 = await client.post(
            f"{BASE_URL}/linkedin/search",
            headers={**HEADERS, "content-type": "application/json"},
            params={"account_id": UNIPILE_ACCOUNT_ID, "limit": 5},
            json={"api": "classic", "category": "people", "keywords": "nicat rzazade"},
        )
    print("POST /linkedin/search status:", resp2.status_code)
    print(resp2.text[:1000])


if __name__ == "__main__":
    asyncio.run(main())