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
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            f"{BASE_URL}/linkedin/search",
            headers={**HEADERS, "content-type": "application/json"},
            params={"account_id": UNIPILE_ACCOUNT_ID, "limit": 25},
            json={"api": "classic", "category": "people", "keywords": "developer"},
        )
    data = resp.json()
    items = data.get("items", [])
    print("Status:", resp.status_code)
    print("Qaytarılan nəticə sayı:", len(items))
    print("Cursor var mı:", bool(data.get("cursor")))
    print("Tam cavab (ilk 2000 simvol):")
    print(resp.text[:2000])


if __name__ == "__main__":
    asyncio.run(main())