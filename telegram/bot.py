import asyncio
import os
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher
from aiogram.types import Message
from aiogram.filters import CommandStart

from core.orchestrator import handle_task

load_dotenv()

bot = Bot(token=os.getenv("TELEGRAM_BOT_TOKEN"))
dp = Dispatcher()


@dp.message(CommandStart())
async def handle_start(message: Message):
    await message.answer("Salam Azər! Mən Director-am, hazıram.")


@dp.message()
async def handle_message(message: Message):
    await bot.send_chat_action(message.chat.id, "typing")
    text = await handle_task(message.text, message.chat.id)
    await message.answer(text, disable_web_page_preview=True)


async def main():
    print("Bot işə düşdü, gözləyir...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())