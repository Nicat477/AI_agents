import hashlib

from fastapi import FastAPI, Request
from core.orchestrator import handle_task
from core.integrations.linkedin_unipile import message_execute
from core.dedup import is_duplicate_event

app = FastAPI()


def _event_key(data: dict, provider_id: str, text: str) -> str:
    """Unipile-dən gələn hadisənin unikal açarını çıxarır. Əgər payload-da
    hazır bir hadisə/mesaj ID-si varsa onu istifadə edirik (ən etibarlısı);
    yoxdursa, göndərən+mətn+chat_id kombinasiyasından hash düzəldirik."""
    for field in ("message_id", "id", "event_id", "webhook_id"):
        value = data.get(field)
        if value:
            return f"linkedin:{field}:{value}"

    chat_id = data.get("chat_id") or data.get("chat", {}).get("id", "")
    raw = f"{provider_id}:{chat_id}:{text}"
    return "linkedin:hash:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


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
    # Eyni şəxsə bir neçə mesajda eyni satış kontekstini saxlamaq üçün chat
    # identifikatoru yox, kontaktın provider ID-sindən istifadə edilir.
    chat_id = provider_id

    if not provider_id or not text:
        return {"status": "ignored (no text)"}

    event_key = _event_key(data, provider_id, text)
    if is_duplicate_event(event_key):
        print(f"[DEBUG] Təkrar webhook hadisəsi aşkarlandı, ötürülür: {event_key}")
        return {"status": "ignored (duplicate)"}

    print(f"[DEBUG] LinkedIn-dən real mesaj: {sender.get('attendee_name')} — {text!r}")

    reply = await handle_task(
        text,
        chat_id=chat_id,
        entry_agent="sales",
        channel="linkedin",
    )
    print(f"[DEBUG] handle_task cavabı: {reply!r}")
    if reply:
        # Boş cavab ("") qəsdəndir — söhbət artıq bağlıdır və kontakt yenə
        # sadəcə salamlaşma/təşəkkür yazıb, sonsuz nəzakət dövrü yaratmamaq
        # üçün heç bir mesaj GÖNDƏRMİRİK.
        send_result = await message_execute({"provider_id": provider_id, "text": reply})
        print(f"[DEBUG] Göndəriş nəticəsi ({provider_id}): {send_result}")

    return {"status": "ok"}