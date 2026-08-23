from dataclasses import dataclass
from typing import Callable, Awaitable

from core.integrations import email, whatsapp, notify_owner
from core.integrations import linkedin_unipile


@dataclass
class Tool:
    schema: dict
    execute: Callable[[dict], Awaitable[str]]


TOOLS: dict[str, Tool] = {
    "send_email": Tool(email.SCHEMA, email.execute),
    "send_whatsapp": Tool(whatsapp.SCHEMA, whatsapp.execute),
    "notify_owner": Tool(notify_owner.SCHEMA, notify_owner.execute),
    "search_linkedin": Tool(linkedin_unipile.SEARCH_SCHEMA, linkedin_unipile.search_execute),
    "linkedin_invite": Tool(linkedin_unipile.INVITE_SCHEMA, linkedin_unipile.invite_execute),
    "linkedin_message": Tool(linkedin_unipile.MESSAGE_SCHEMA, linkedin_unipile.message_execute),
    "get_linkedin_profile": Tool(linkedin_unipile.PROFILE_SCHEMA, linkedin_unipile.profile_execute),
}

# Tək, aydın yer — hansı agent hansı skill-ə çıxışı var.
AGENT_SKILLS: dict[str, list[str]] = {
    "director": [],
    "hr": [],
    "sales": [
        "send_email",
        "send_whatsapp",
        "notify_owner",
        "search_linkedin",
        "linkedin_invite",
        "linkedin_message",
        "get_linkedin_profile",
    ],
    "marketing": [],
}


def tools_for_agent(agent_name: str) -> list[dict]:
    return [TOOLS[name].schema for name in AGENT_SKILLS.get(agent_name, [])]


def can_use(agent_name: str, tool_name: str) -> bool:
    return tool_name in AGENT_SKILLS.get(agent_name, [])


async def execute_tool(name: str, args: dict) -> str:
    return await TOOLS[name].execute(args)