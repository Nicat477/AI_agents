import hashlib

from fastapi import FastAPI, Request
from core.orchestrator import handle_task
from core.integrations.whatsapp import execute as send_whatsapp
from core.dedup import is_duplicate_event

app = FastAPI()


def _event_key(data: dict) -> str:
    """WhatsApp-dan gələn hadisənin unikal açarını çıxarır. index.js Baileys-in
    öz mesaj ID-sini ('id' sahəsi) göndərirsə onu istifadə edirik (ən etibarlısı);
    yoxdursa, göndərən+mətn kombinasiyasından hash düzəldirik."""
    msg_id = data.get("id")
    if msg_id:
        return f"whatsapp:id:{msg_id}"

    raw = f"{data.get('from', '')}:{data.get('text', '')}"
    return "whatsapp:hash:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


@app.post("/wp-inbound")
async def receive(request: Request):
    data = await request.json()

    event_key = _event_key(data)
    if is_duplicate_event(event_key):
        print(f"[DEBUG] Təkrar webhook hadisəsi aşkarlandı, ötürülür: {event_key}")
        return {"status": "ignored (duplicate)"}

    msg_type = data.get("type", "text")

    if msg_type == "audio":
        reply = await handle_task(
            "",
            chat_id=data["from"],
            entry_agent="sales",
            channel="whatsapp",
            audio={
                "base64": data["audio_base64"],
                "mime_type": data.get("mime_type", "audio/ogg"),
            },
        )
    else:
        reply = await handle_task(
            data["text"],
            chat_id=data["from"],
            entry_agent="sales",
            channel="whatsapp",
        )

    if reply:
        # Boş cavab ("") qəsdəndir — söhbət artıq bağlıdır və müştəri yenə
        # sadəcə salamlaşma/təşəkkür yazıb, sonsuz nəzakət dövrü yaratmamaq
        # üçün heç bir mesaj GÖNDƏRMİRİK.
        await send_whatsapp({"to": data["from"], "body": reply})
    return {"status": "ok"}