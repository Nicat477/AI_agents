import os
from dotenv import load_dotenv
from google import genai
from core.prompt_loader import build_system_prompt

load_dotenv()
client = genai.Client(api_key=os.getenv("GOOGLE_API_KEY"))

AGENT_MODELS = {
    "director": "gemini-3.5-flash-lite",
    "hr": "gemini-3.6-flash",
    "sales": "gemini-3.6-flash",
    "marketing": "gemini-3.6-flash",
}

DEFAULT_MODEL = "gemini-3.6-flash"


async def call_agent(
    agent_name: str,
    user_message: str,
    tools: list | None = None,
    previous_interaction_id: str | None = None,
):
    system_prompt = build_system_prompt(agent_name)
    kwargs = {
        "model": AGENT_MODELS.get(agent_name, DEFAULT_MODEL),
        "input": user_message,
        "system_instruction": system_prompt,
    }
    if tools:
        kwargs["tools"] = tools
    if previous_interaction_id:
        kwargs["previous_interaction_id"] = previous_interaction_id

    return await client.aio.interactions.create(**kwargs)


async def submit_tool_result(
    agent_name: str,
    previous_interaction_id: str,
    call_name: str,
    call_id: str,
    result: str,
    tools: list | None = None,
):
    kwargs = {
        "model": AGENT_MODELS.get(agent_name, DEFAULT_MODEL),
        "previous_interaction_id": previous_interaction_id,
        "input": [
            {
                "type": "function_result",
                "name": call_name,
                "call_id": call_id,
                "result": result,
            }
        ],
    }
    if tools:
        kwargs["tools"] = tools
    return await client.aio.interactions.create(**kwargs)