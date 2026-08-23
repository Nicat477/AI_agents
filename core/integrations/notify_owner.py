import os
from aiogram import Bot

SCHEMA = {
    "type": "function",
    "name": "notify_owner",
    "description": (
        "Azerə Telegram vasitəsilə birbaşa bildiriş göndərir. Yalnız bu hallarda çağır: "
        "(1) kontakt ilk dəfə cavab yazanda, (2) görüş razılaşdırılanda, "
        "(3) sən cavab verə bilmədiyin/çaşdığın halda — məs. qiymət/detal sualı, "
        "mənfi reaksiya."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "reason": {
                "type": "string",
                "enum": ["first_reply", "meeting_scheduled", "stuck"],
            },
            "summary": {"type": "string", "description": "Qısa, konkret izah — kim, nə baş verdi"},
        },
        "required": ["reason", "summary"],
    },
}

OWNER_CHAT_ID = os.getenv("TELEGRAM_OWNER_CHAT_ID")
_bot: Bot | None = None


def _get_bot() -> Bot:
    global _bot
    if _bot is None:
        _bot = Bot(token=os.getenv("TELEGRAM_BOT_TOKEN"))
    return _bot


async def execute(args: dict) -> str:
    if not OWNER_CHAT_ID:
        return "❌ .env-də TELEGRAM_OWNER_CHAT_ID tapılmadı."

    icons = {"first_reply": "💬", "meeting_scheduled": "📅", "stuck": "⚠️"}
    icon = icons.get(args["reason"], "ℹ️")
    text = f"{icon} LinkedIn bildirişi ({args['reason']})\n\n{args['summary']}"

    bot = _get_bot()
    await bot.send_message(int(OWNER_CHAT_ID), text)
    return "Bildiriş göndərildi."