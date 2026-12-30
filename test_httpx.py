import httpx
import asyncio


async def main():
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get("https://api39.unipile.com:16990/api/v1/webhooks")
        print(r.status_code, r.text)


asyncio.run(main())