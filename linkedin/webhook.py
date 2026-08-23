from fastapi import FastAPI, Request
from core.orchestrator import handle_task
from core.integrations.linkedin_unipile import message_execute

app = FastAPI()


@app.post("/linkedin-inbound")
async def receive(request: Request):
    data = await request.json()

    if data.get("event") != "message_received":
        return {"status": "ignored"}

    if data.get("is_sender"):
        # Bizim özümüzün göndərdiyi mesajdır — sonsuz dövrənin qarşısını alırıq
        return {"status": "ignored (own message)"}

    sender = data.get("sender", {})
    provider_id = sender.get("attendee_provider_id")
    text = data.get("message")
    chat_id = f"linkedin:{data.get('chat_id')}"

    if not provider_id or not text:
        return {"status": "ignored (no text)"}

    print(f"[DEBUG] LinkedIn-dən real mesaj: {sender.get('attendee_name')} — {text!r}")

    reply = await handle_task(text, chat_id=chat_id, entry_agent="sales")
    await message_execute({"provider_id": provider_id, "text": reply})

    return {"status": "ok"}