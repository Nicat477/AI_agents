"""Director-in başlatdığı soyuq (cold) outreach axını.

Bunlar director-in özü tapıb seçdiyi (və ya birbaşa verdiyi) kontaktlara
SALES agentinin adından İLK mesajı yazdırıb göndərir, sonra söhbəti
conversation_store-da saxlayır ki, gələn cavablar mövcud
whatsapp/linkedin webhook-ları vasitəsilə eyni kontekstlə davam etsin.
"""

from core.conversation_store import get_conversation, save_conversation
from core.llm_client import call_agent
from core.integrations.linkedin_unipile import message_execute
from core.integrations.whatsapp import execute as send_whatsapp

INITIAL_OUTREACH_INSTRUCTION_TMPL = """
SƏNİN İŞ REJİMİN: Bu, SƏNİN başlatdığın İLK soyuq mesajdır — kontakt hələ sənə
yazmayıb, sən ona yazırsan. Director sənə bu kontakti və məqsədi verib: {context}

Yalnız kontakta göndəriləcək qısa (2-3 cümlə), təbii, peşəkar İLK mesajı yaz.
Heç bir izah, tool çağırışı, daxili qeyd və ya təsdiq sorğusu yazma — mətn
birbaşa kontakta gedəcək. Özünü "ProLog Sales" komandası kimi təqdim et,
Director/agentlər/bot infrastrukturundan danışma. Bir dəfəyə bütün paketi
tökmə — maraq oyadan, bir yüngül sual/dəyər cümləsi ilə bitir.
""".strip()


def _conversation_key(channel: str, chat_id) -> str:
    return f"{channel}:{chat_id}"


async def _draft_first_message(target_name: str, context: str):
    return await call_agent(
        "sales",
        f"{target_name} adlı şəxsə ilk soyuq mesajı yaz.",
        runtime_instruction=INITIAL_OUTREACH_INSTRUCTION_TMPL.format(context=context),
    )


async def start_outbound_linkedin(provider_id: str, name: str, context: str, db_task=None) -> str:
    existing = await get_conversation(_conversation_key("linkedin", provider_id))
    if existing:
        return (
            f"⚠️ {name} ({provider_id}) ilə artıq söhbət mövcuddur (status: {existing.status}). "
            f"Təkrar 'ilk giriş' mesajı göndərmədim — eyni kontakta yenidən soyuq salamlaşma "
            f"getsə, qeyri-peşəkar görünər. Fərqli, YENİ bir mövzu üçün əlaqə saxlamaq "
            f"istəyirsinizsə, mənə açıq şəkildə bildirin."
        )

    sales_resp = await _draft_first_message(name, context)
    first_message = sales_resp.output_text or "Salam!"

    result = await message_execute({"provider_id": provider_id, "text": first_message})

    await save_conversation(
        conversation_key=_conversation_key("linkedin", provider_id),
        channel="linkedin",
        agent="sales",
        interaction_id=sales_resp.id,
        task_id=db_task.id if db_task else None,
        task_description=context,
    )
    return f"{name} ({provider_id}): {result}"


async def start_outbound_whatsapp(phone: str, name: str, context: str, db_task=None) -> str:
    existing = await get_conversation(_conversation_key("whatsapp", phone))
    if existing:
        return (
            f"⚠️ {phone} ilə artıq söhbət mövcuddur (status: {existing.status}). "
            f"Təkrar 'ilk giriş' mesajı göndərmədim — eyni kontakta yenidən soyuq salamlaşma "
            f"getsə, qeyri-peşəkar görünər. Fərqli, YENİ bir mövzu üçün əlaqə saxlamaq "
            f"istəyirsinizsə, mənə açıq şəkildə bildirin."
        )

    sales_resp = await _draft_first_message(name or phone, context)
    first_message = sales_resp.output_text or "Salam!"

    result = await send_whatsapp({"to": phone, "body": first_message})

    await save_conversation(
        conversation_key=_conversation_key("whatsapp", phone),
        channel="whatsapp",
        agent="sales",
        interaction_id=sales_resp.id,
        task_id=db_task.id if db_task else None,
        task_description=context,
    )
    return f"{phone}: {result}"