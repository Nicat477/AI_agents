import asyncio
from core.llm_client import call_agent


async def test():
    reply = await call_agent("director", "Salam, sən kimsən, nə edə bilərsən?")
    print(reply)


if __name__ == "__main__":
    asyncio.run(test())
