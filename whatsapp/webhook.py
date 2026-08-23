from fastapi import FastAPI, Request
from core.orchestrator import handle_task
from core.integrations.whatsapp import execute as send_whatsapp

app = FastAPI()


@app.post("/wp-inbound")
async def receive(request: Request):
    data = await request.json()
    reply = await handle_task(data["text"], chat_id=data["from"], entry_agent="sales")
    await send_whatsapp({"to": data["from"], "body": reply})
    return {"status": "ok"}