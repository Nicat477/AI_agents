import asyncio
import os
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart

from core.orchestrator import handle_task, pop_pending_buttons, start_outreach_by_index

load_dotenv()

bot = Bot(token=os.getenv("TELEGRAM_BOT_TOKEN"))
dp = Dispatcher()
OWNER_CHAT_ID = os.getenv("TELEGRAM_OWNER_CHAT_ID")
DIRECTOR_GREETING = "Salam, Azər! Director buradadır. Satış, HR və ya marketing tapşırığını yaza bilərsiniz."
GREETING_MESSAGES = {
    "salam",
    "salam direktor",
    "salam, direktor",
    "salam director",
    "salam, director",
}


def _is_owner(message: Message) -> bool:
    # Dəyər boş saxlanıbsa lokal test üçün əvvəlki davranışı qoruyuruq.
    return not OWNER_CHAT_ID or str(message.chat.id) == OWNER_CHAT_ID


def _one_candidate_keyboard(index: int) -> InlineKeyboardMarkup:
    """Hər namizəd üçün TƏK bir 'əlaqə saxla' düyməsi — bu, həmin namizədin
    öz mesajının altında göstərilir, ümumi siyahının altında yox."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="✅ Əlaqə saxla", callback_data=f"outreach:{index}")]]
    )


def _format_one_candidate(index: int, c: dict) -> str:
    headline = c.get("headline") or "-"
    location = c.get("location") or "-"
    return f"{index}. {c['name']} — {headline} ({location})"


@dp.message(CommandStart())
async def handle_start(message: Message):
    if not _is_owner(message):
        return
    await message.answer(DIRECTOR_GREETING)


@dp.message()
async def handle_message(message: Message):
    if not _is_owner(message):
        return

    if (message.text or "").strip().lower() in GREETING_MESSAGES:
        await message.answer(DIRECTOR_GREETING)
        return

    await bot.send_chat_action(message.chat.id, "typing")
    text = await handle_task(message.text or "", message.chat.id)
    await message.answer(text, disable_web_page_preview=True)

    candidates = pop_pending_buttons(message.chat.id)
    if candidates:
        for i, cand in enumerate(candidates, start=1):
            await message.answer(
                _format_one_candidate(i, cand),
                reply_markup=_one_candidate_keyboard(i),
            )


@dp.callback_query(F.data.startswith("outreach:"))
async def handle_outreach_button(callback: CallbackQuery):
    if OWNER_CHAT_ID and str(callback.message.chat.id) != OWNER_CHAT_ID:
        await callback.answer()
        return

    index = int(callback.data.split(":")[1])
    await callback.answer("Göndərilir...")
    result = await start_outreach_by_index(callback.message.chat.id, index)
    await callback.message.answer(result)


async def main():
    print("Bot işə düşdü, gözləyir...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())