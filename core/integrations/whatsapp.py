import os
import httpx

SCHEMA = {
    "type": "function",
    "name": "send_whatsapp",
    "description": "WhatsApp-dan mesaj göndərir. Yalnız istifadəçi mətni açıq şəkildə təsdiqləyəndən sonra çağır.",
    "parameters": {
        "type": "object",
        "properties": {
            "to": {"type": "string", "description": "Alıcının nömrəsi, istənilən formatda (məs. +994 50 123 45 67, 994501234567 və s.)"},
            "body": {"type": "string", "description": "Mesajın mətni"},
        },
        "required": ["to", "body"],
    },
}

BRIDGE_URL = os.getenv("WHATSAPP_BRIDGE_URL", "http://localhost:3001")


def _normalize(to: str) -> str:
    """Sales istənilən formatda nömrə yaza bilər (+994 50 ..., boşluqlu, tirəli və s.) —
    biz özümüz təmizləyib düzgün formata salırıq, modeldən dəqiqlik gözləmirik."""
    if "@" in to:
        return to  # artıq tam formatdadır, toxunma
    digits = "".join(c for c in to if c.isdigit())
    return f"{digits}@s.whatsapp.net"


async def execute(args: dict) -> str:
    to = _normalize(args["to"])

    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(
                f"{BRIDGE_URL}/send",
                json={"to": to, "message": args["body"]},
                timeout=15,
            )
        except httpx.RequestError as e:
            return f"❌ Göndərilmədi. Körpüyə çatmaq olmur: {e}"

    if resp.status_code != 200:
        return f"❌ Göndərilmədi. Xəta: {resp.text[:300]}"
    return "✅ WhatsApp mesajı göndərildi."