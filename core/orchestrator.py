from dataclasses import dataclass
import random
import re

from core.conversation_store import delete_conversation, get_conversation, save_conversation
from core.llm_client import call_agent, submit_tool_result
from core.integrations.registry import tools_for_agent, execute_tool, can_use
from core.integrations.whatsapp import normalize_recipient
from core.integrations.linkedin_unipile import search_candidates, resolve_provider_id
from core.director_outreach import start_outbound_linkedin, start_outbound_whatsapp
from core.task_store import create_task, update_status

DELEGATE_TOOL = {
    "type": "function",
    "name": "delegate_task",
    "description": (
        "Tapşırığı müvafiq şöbəyə həvalə et. Yalnız tapşırıq aydın "
        "şəkildə HR, Sales və ya Marketing-ə aiddirsə istifadə et. "
        "Ümumi sual/salamlaşma üçün istifadə etmə — ona özün cavab ver. "
        "Mail göndərmə ilə bağlı hər hansı tapşırıq (test mail, kampaniya, "
        "real göndəriş daxil) HƏMİŞƏ Sales-ə həvalə olunur — Marketing-ə yox. "
        "DİQQƏT: kimlərisə (istənilən vəzifədə — HR, rəhbər, mütəxəssis) "
        "LinkedIn-də TAPMAQ/AXTARMAQ/ƏLAQƏ QURMAQ tapşırığı HƏMİŞƏ Sales-ə "
        "aiddir. HR yalnız DAXİLİ kadr işləri üçündür. Konkret 'top N nəfər "
        "tap' və ya 'bu profillə/nömrə ilə əlaqə saxla' tapşırıqları üçün "
        "bunun əvəzinə find_linkedin_candidates / start_linkedin_outreach / "
        "start_direct_contact istifadə et."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "agent": {"type": "string", "enum": ["hr", "sales", "marketing"]},
            "task_type": {
                "type": "string",
                "enum": ["email", "call", "content", "hr_query", "other"],
            },
            "task": {"type": "string"},
        },
        "required": ["agent", "task_type", "task"],
    },
}

FIND_CANDIDATES_TOOL = {
    "type": "function",
    "name": "find_linkedin_candidates",
    "description": (
        "LinkedIn-də müəyyən vəzifə/bölgədə insan siyahısı tapır (məs. 'Azərbaycanda "
        "top 50 Senior Android Developer', 'IT biznes analitiki', 'DevOps Engineer'). "
        "İstənilən vəzifə ola bilər. Nəticəni nömrələnmiş cədvəl kimi göstərir — Director "
        "sonra bu nömrələrdən seçib start_linkedin_outreach çağıra bilər. Yalnız Director "
        "açıq axtarış tapşırığı verəndə çağır. DİQQƏT: 'count' sahəsi burda İSTƏNİLƏN "
        "ədəd ola bilər (1-10 arası) — bu, start_linkedin_outreach-dəki 'maksimum 3 "
        "seçim' limiti ilə ƏLAQƏLİ DEYİL, ONU QARIŞDIRMA. İstifadəçi '5 nəfər tap' desə "
        "count=5, '10 nəfər tap' desə count=10 ver — özündən azaltma."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "role": {"type": "string", "description": "Axtarılan vəzifə, məs. 'Senior Android Developer'"},
            "region": {"type": "string", "description": "Bölgə, məs. 'Azerbaijan'. Verilməyibsə boş burax."},
            "count": {
                "type": "integer",
                "description": "Neçə nəfər axtarılsın — 1 ilə 10 arası, İSTİFADƏÇİNİN dediyi dəqiq rəqəm.",
            },
        },
        "required": ["role", "count"],
    },
}

START_OUTREACH_TOOL = {
    "type": "function",
    "name": "start_linkedin_outreach",
    "description": (
        "Ən son find_linkedin_candidates cədvəlindən seçilmiş (maksimum 3) indeksli "
        "şəxslərlə Sales agentinin LinkedIn hesabından daimi əlaqəni başladır: sales "
        "agent ilk soyuq mesajı yazır, göndərir və söhbəti yadda saxlayır ki, kontakt "
        "cavab verdikcə avtomatik davam etsin. Yalnız Director açıq şəkildə indeks(lər) "
        "seçib əlaqə saxlamağı tapşıranda çağır — maksimum 3 indeks."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "indices": {
                "type": "array",
                "items": {"type": "integer"},
                "description": "Son göstərilən cədvəldəki 1-based indekslər, maksimum 3",
            },
            "context": {
                "type": "string",
                "description": "Bu insanlara nə üçün/nə təklif edilərək yazılır (Sales-ə göndəriləcək kontekst)",
            },
        },
        "required": ["indices", "context"],
    },
}

DIRECT_CONTACT_TOOL = {
    "type": "function",
    "name": "start_direct_contact",
    "description": (
        "Director axtarış aparmadan, konkret bir LinkedIn profili (URL və ya username) "
        "ya da konkret bir WhatsApp nömrəsi verib, YALNIZ o şəxslə (seçilən kanalda) "
        "əlaqə saxlamağı tapşıranda çağır."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "channel": {"type": "string", "enum": ["linkedin", "whatsapp"]},
            "target": {
                "type": "string",
                "description": "LinkedIn profil URL/username, ya da whatsapp nömrəsi (beynəlxalq formatda)",
            },
            "context": {"type": "string", "description": "Nə üçün əlaqə saxlanılır / nə təklif olunacaq"},
        },
        "required": ["channel", "target", "context"],
    },
}

DIRECTOR_TOOLS = [DELEGATE_TOOL, FIND_CANDIDATES_TOOL, START_OUTREACH_TOOL, DIRECT_CONTACT_TOOL]

CONFIRMATION_TOOL = {
    "type": "function",
    "name": "request_confirmation",
    "description": (
        "İstifadəçidən EYNİ tapşırıq üçün əlavə məlumat və ya təsdiq istəməli "
        "olanda bunu çağır — sadə mətn cavabı yazma."
    ),
    "parameters": {
        "type": "object",
        "properties": {"question": {"type": "string"}},
        "required": ["question"],
    },
}

RESET_COMMANDS = {"/yeni", "yeni", "yeni sual", "sıfırla", "/reset"}
NEW_TASK_MARKERS = ["tapşırıq ver", "task ver"]
MAX_OUTREACH_SELECTION = 5

# Söhbəti bağlayan tipik ifadələr — bunlar gələndə LLM-i çağırmadan, kodda
# dayanırıq. Modelin bunu HƏR DƏFƏ düzgün tutacağına etibar etmək riskli olardı
# (bəzən yenə sual/təklif verə bilər), ona görə deterministik yoxlama edirik.
_CLOSING_PATTERNS = [
    r"sa[ğg] ol(un)?",
    r"t[əe]şəkk[üu]r(l[əe]r)?( edirəm)?",
    r"\btşk\b",
    r"h[əe]l[əe]lik",
    r"g[öo]r[üu]ş[əe]rik",
    r"sa[ğg]l[ıi]qla",
    r"^ok(ey)?[.,!]*$",
    r"\bbye\b",
    r"\bthanks?\b",
    r"thank you",
]
_CLOSING_REGEX = re.compile("|".join(f"(?:{p})" for p in _CLOSING_PATTERNS), re.IGNORECASE)

_CLOSING_REPLIES = [
    "Dəyərli vaxtınıza görə təşəkkür edirəm, uğurlar arzulayıram! 🙌",
    "Rica edirəm, hər zaman əlaqədəyik. Uğurlu günlər! 🙌",
    "Çox sağ olun, sualınız olsa buradayam. Uğurlar! 🙌",
]


def _is_closing_message(text: str) -> bool:
    """Mesajın ƏSASƏN bir bağlanış/təşəkkür ifadəsi olub-olmadığını yoxlayır.
    Yalnız QISA mesajlarda (~6 sözə qədər) closing pattern axtarırıq —
    beləliklə 'sağ olun, amma bir sualım var idi...' kimi uzun, məzmunlu
    mesajlar səhvən bağlanış sayılmır."""
    stripped = text.strip()
    if not stripped or len(stripped.split()) > 6:
        return False
    return bool(_CLOSING_REGEX.search(stripped))


# ---------- Gərginlik/əsəbilik siqnalı (HEARD-i gücləndirmək üçün) ----------
# Modelin bunu HƏR DƏFƏ özü tutacağına etibar etmək riskli olardı, ona görə
# aydın, deterministik siqnalları koddan da yoxlayıb əlavə xatırlatma veririk.
_FRUSTRATION_WORDS = [
    "bezdim", "cana doydum", "aldatma", "aldatdınız", "biabırçı", "rüsvayçı",
    "vecinə deyil", "cavab vermirsiniz", "neçə dəfə deyim", "axmaqlıq",
    "berbad", "iyrənc", "bıktım", "usandım",
]


def _detect_tension(text: str) -> bool:
    """Mesajda gərginlik/əsəbilik siqnalı olub-olmadığını yoxlayır:
    - həddindən artıq BÖYÜK HƏRF nisbəti,
    - ardıcıl çoxlu nida işarəsi ("!!!", "???"),
    - məlum məyusluq/əsəbilik ifadələri."""
    stripped = text.strip()
    if not stripped:
        return False

    letters = [c for c in stripped if c.isalpha()]
    if letters:
        upper_ratio = sum(1 for c in letters if c.isupper()) / len(letters)
        if upper_ratio > 0.6 and len(letters) >= 8:
            return True

    if re.search(r"[!?]{3,}", stripped):
        return True

    lowered = stripped.lower()
    return any(word in lowered for word in _FRUSTRATION_WORDS)


TENSION_INSTRUCTION = """
DİQQƏT — bu mesajda gərginlik/əsəbilik siqnalı var (böyük hərflər, çoxlu
nida işarəsi və ya məyusluq ifadəsi). Cavabına başlamazdan əvvəl HEARD
ardıcıllığını tətbiq et:
1. Hear — heç bir sual vermədən, kəsmədən, əvvəlcə onun nə dediyini qəbul et.
2. Empathize — hissini AÇIQ etiraf et ("Başa düşürəm, bu narahatlığa
   haqlısınız", "Həqiqətən bezdirici ola bilər").
3. Apologize — təqsir harda olur-olmasın, təcrübə üçün qısa təəssüf bildir.
4. YALNIZ bundan sonra həll/məlumat təklif et — birbaşa məlumat/kataloqla
   başlama.
Öz tonunu aşağı sal: qısa, sakit cümlələr, exclamation/emoji işlətmə, tələsik
görünmə. Söyüş/hədə gəlsə, nəzakətlə sərhəd qoy, amma söhbəti kəsmə.
""".strip()


# ---------- Davam edən söhbətdə təkrar salamlaşmanın kod səviyyəsində qarşısı ----------
# Prompt-da "hər mesajda salamlaşma" qadağan olunsa da, model bəzən yenə
# "Salam, [Ad] bəy/xanım" ilə başlaya bilər — bunu DAVAM EDƏN (ilk mesaj
# olmayan) növbələrdə kod səviyyəsində də təmizləyirik.
_GREETING_PREFIX_RE = re.compile(
    r"^\s*salam[,!.\s]*(?:[a-zA-ZəÖüğıçşĞÜŞÇÖİıƏöü]+\s+)?(?:bəy|xanım)?[,!.\s]*",
    re.IGNORECASE,
)


def _strip_repeated_greeting(text: str) -> str:
    if not text:
        return text
    cleaned = _GREETING_PREFIX_RE.sub("", text, count=1).strip()
    # Salamdan sonra mənalı mətn qalmayıbsa (məs. mesaj sadəcə "Salam!" idisə),
    # orijinalı saxla — tam boş cavab göndərmə.
    return cleaned if cleaned else text

_pending: dict[int, dict] = {}
# Director-in chat-i üzrə son find_linkedin_candidates nəticəsi (indeks seçimi üçün).
# {chat_id: {"candidates": [...], "role": str, "region": str|None}}
_last_search: dict = {}
# Telegram düymələri üçün: YALNIZ son axtarışdan sonra BİR dəfə göstərilməli
# namizəd siyahısı. bot.py bunu oxuyub istehlak edir (pop), _last_search isə
# geriyə (callback zamanı indeks həll etmək üçün) daimi qalır.
_pending_buttons: dict = {}


def get_last_candidates(chat_id) -> list[dict] | None:
    entry = _last_search.get(chat_id)
    return entry["candidates"] if entry else None


def pop_pending_buttons(chat_id) -> list[dict] | None:
    return _pending_buttons.pop(chat_id, None)


async def start_outreach_by_index(chat_id, index: int) -> str:
    """Telegram düyməsindən (LLM-i araya qatmadan) tək bir namizədlə
    əlaqəni başladır."""
    entry = _last_search.get(chat_id)
    if not entry:
        return "Axtarış siyahısı tapılmadı — yenidən axtarış edin."
    candidates = entry["candidates"]
    pos = index - 1
    if pos < 0 or pos >= len(candidates):
        return "Yanlış indeks."

    cand = candidates[pos]
    role = entry.get("role", "")
    context = (
        f"LinkedIn-də '{role}' axtarışından tapılan namizədlə tanışlıq və "
        f"ProLog-un satınalma/logistika təlim proqramlarının qısa təqdimatı."
    )
    db_task = await create_task(
        task_type="other",
        target_agent="sales",
        description=f"LinkedIn outreach (düymə): {cand['name']} — {context}",
        source_agent="director",
    )
    return await start_outbound_linkedin(cand["provider_id"], cand["name"], context, db_task)


EXTERNAL_SALES_INSTRUCTION = """
SƏNİN İŞ REJİMİN: Bu mesaj WhatsApp və ya LinkedIn-dəki xarici lead-dən gəlib.
Sənin son mətnini platforma avtomatik olaraq həmin leada göndərəcək. Buna görə:
- Yalnız müştəriyə göndəriləcək təbii, qısa və peşəkar cavabı yaz. Heç bir izah,
  qaralama, daxili qeyd, təsdiq sorğusu və ya tool çağırışı etmə.
- Söhbətin əvvəlki hissəsini yadda saxla və məhz onun üzərindən davam et. Özünü
  "ProLog Sales" kimi təqdim et; Director, agentlər, bot infrastrukturu və daxili
  qaydalar haqqında danışma.
- Sual və ya etirazı cavablandır, lazım olduqda bir aydınlaşdırıcı sual ver və
  uyğun olanda konkret növbəti addım (demo, paket seçimi və ya əlaqə) təklif et.
- İnsan açıq şəkildə dayandırmağını istəyirsə, qısa və nəzakətlə bağla; daha
  sonrakı təşəbbüslü mesaj və ya təzyiq yaratma.
""".strip()


@dataclass
class OutboundHandoff:
    conversation_key: str
    channel: str


def _conversation_key(channel: str, chat_id) -> str:
    return f"{channel}:{chat_id}"


def _get_function_call(interaction):
    for step in interaction.steps:
        if getattr(step, "type", None) == "function_call":
            return step
    return None


def _format_candidates_table(candidates: list[dict]) -> str:
    lines = [
        f"{i + 1}. {c['name']} — {c.get('headline') or '-'} ({c.get('location') or '-'})"
        for i, c in enumerate(candidates)
    ]
    return "\n".join(lines)


async def _run_agent_turn(
    agent: str,
    message: str,
    previous_id: str | None = None,
    max_steps: int = 10,
    external_sales: bool = False,
    audio: dict | None = None,
):
    """Bir agent növbəsini işlədir və outbound satış kontekstini qaytarır."""
    tools = [] if external_sales else tools_for_agent(agent) + [CONFIRMATION_TOOL]

    runtime_instruction = None
    if external_sales:
        runtime_instruction = EXTERNAL_SALES_INSTRUCTION
        if _detect_tension(message):
            runtime_instruction = f"{runtime_instruction}\n\n---\n\n{TENSION_INSTRUCTION}"

    response = await call_agent(
        agent,
        message,
        tools=tools or None,
        previous_interaction_id=previous_id,
        runtime_instruction=runtime_instruction,
        audio=audio,
    )
    handoffs: list[OutboundHandoff] = []

    for _ in range(max_steps):
        call = _get_function_call(response)

        if call is None:
            return response.output_text or "Cavab hazırlaya bilmədim.", response.id, handoffs

        if external_sales:
            return "Üzr istəyirəm, hazırda cavab verə bilmirəm.", response.id, handoffs

        if call.name == "request_confirmation":
            return call.arguments["question"], response.id, handoffs

        if not can_use(agent, call.name):
            return "⚠️ Bu əməliyyat üçün icazən yoxdur.", None, handoffs

        result = await execute_tool(call.name, call.arguments)
        response = await submit_tool_result(agent, response.id, call.name, call.id, result, tools=tools)

        if result.startswith("✅") and call.name == "send_whatsapp":
            handoffs.append(
                OutboundHandoff(
                    conversation_key=_conversation_key("whatsapp", normalize_recipient(call.arguments["to"])),
                    channel="whatsapp",
                )
            )
        elif result.startswith("✅") and call.name == "linkedin_message":
            handoffs.append(
                OutboundHandoff(
                    conversation_key=_conversation_key("linkedin", call.arguments["provider_id"]),
                    channel="linkedin",
                )
            )

    return (
        response.output_text
        or "Bu axtarış bir neçə addım tələb etdi, texniki addım limitinə çatdım — "
           "tapdığım siyahı NATAMAM ola bilər. 'Davam et' yazsanız, qaldığım "
           "yerdən (cursor-dan) davam edərəm."
    ), response.id, handoffs


async def _save_handoffs(handoffs: list[OutboundHandoff], interaction_id: str | None, task) -> None:
    """Telegram-dakı ilk outreach-i kontaktın gələcək söhbətinə bağlayır."""
    if not interaction_id:
        return

    for handoff in handoffs:
        await save_conversation(
            conversation_key=handoff.conversation_key,
            channel=handoff.channel,
            agent="sales",
            interaction_id=interaction_id,
            task_id=task.id,
            task_description=task.description,
        )


async def _handle_director_tool_call(call, chat_id) -> str:
    """delegate_task istisna olmaqla, director-in yeni axtarış/outreach alətlərini icra edir."""

    if call.name == "find_linkedin_candidates":
        requested_count = call.arguments["count"]
        count = max(1, min(requested_count, 10))
        role = call.arguments["role"]
        region = call.arguments.get("region")
        candidates, limit_hit = await search_candidates(role, region, count)
        _last_search[chat_id] = {"candidates": candidates, "role": role, "region": region}
        if not candidates:
            _pending_buttons.pop(chat_id, None)
            if limit_hit:
                return "⚠️ Gündəlik LinkedIn axtarış limiti dolub, ona görə heç bir nəticə gətirə bilmədim. Sabah davam edilə bilər."
            return "Heç bir nəticə tapılmadı."

        _pending_buttons[chat_id] = candidates

        note = ""
        if len(candidates) < count:
            if limit_hit:
                note = f"\n\n⚠️ Gündəlik LinkedIn axtarış limiti dolduğu üçün yalnız {len(candidates)} nəfər tapa bildim (istənilən {count} yox)."
            else:
                note = f"\n\nQeyd: bu şərtlərə uyğun LinkedIn-də cəmi {len(candidates)} nəfər tapıldı (istənilən {count} yox)."

        # Cədvəli burda TÖKMÜRÜK — hər namizəd bot.py tərəfindən ayrıca mesaj
        # kimi, öz "əlaqə saxla" düyməsi ilə göndəriləcək. Burda yalnız qısa
        # baş xülasə qaytarırıq.
        return f"{len(candidates)} nəfər tapıldı, aşağıda hər biri ayrıca göstərilir:{note}"

    if call.name == "start_linkedin_outreach":
        indices = call.arguments["indices"][:MAX_OUTREACH_SELECTION]
        context = call.arguments["context"]
        entry = _last_search.get(chat_id)
        candidates = entry["candidates"] if entry else []
        if not candidates:
            return "Əvvəlcə find_linkedin_candidates ilə axtarış aparılmalıdır."

        started = []
        for idx in indices:
            pos = idx - 1
            if pos < 0 or pos >= len(candidates):
                continue
            cand = candidates[pos]
            db_task = await create_task(
                task_type="other",
                target_agent="sales",
                description=f"LinkedIn outreach: {cand['name']} — {context}",
                source_agent="director",
            )
            started.append(
                await start_outbound_linkedin(cand["provider_id"], cand["name"], context, db_task)
            )
        return "Əlaqə başladıldı:\n" + "\n".join(started) if started else "Uyğun indeks tapılmadı."

    if call.name == "start_direct_contact":
        channel = call.arguments["channel"]
        target = call.arguments["target"]
        context = call.arguments["context"]

        if channel == "linkedin":
            info = await resolve_provider_id(target)
            if not info["ok"]:
                return (
                    f"❌ Bu LinkedIn profili tapılmadı (identifier: {info['identifier']}, "
                    f"status: {info['status']}).\nUnipile cavabı: {info['body']}"
                )
            db_task = await create_task(
                task_type="other",
                target_agent="sales",
                description=f"Direct LinkedIn outreach: {info['name']} — {context}",
                source_agent="director",
            )
            result = await start_outbound_linkedin(info["provider_id"], info["name"], context, db_task)
            if info.get("unverified"):
                result = (
                    "⚠️ Dəqiq URL uyğunluğu tapılmadı, axtarışdakı ən yaxın nəticə istifadə olundu — "
                    "zəhmət olmasa profilin doğru olduğunu təsdiqlə.\n" + result
                )
            return result

        phone = normalize_recipient(target)
        db_task = await create_task(
            task_type="other",
            target_agent="sales",
            description=f"Direct WhatsApp outreach: {phone} — {context}",
            source_agent="director",
        )
        return await start_outbound_whatsapp(phone, phone, context, db_task)

    return "Naməlum tapşırıq."


async def handle_task(
    user_message: str,
    chat_id,
    entry_agent: str = "director",
    channel: str = "telegram",
    audio: dict | None = None,
) -> str:
    conversation_key = _conversation_key(channel, chat_id)

    if user_message.strip().lower() in RESET_COMMANDS:
        _pending.pop(chat_id, None)
        _last_search.pop(chat_id, None)
        _pending_buttons.pop(chat_id, None)
        await delete_conversation(conversation_key)
        return "✅ Söhbət sıfırlandı — yeni mövzu ilə yaza bilərsiniz."

    if entry_agent == "director" and any(m in user_message.lower() for m in NEW_TASK_MARKERS):
        _pending.pop(chat_id, None)
    else:
        pending = _pending.get(chat_id)
        if pending:
            text, new_id, handoffs = await _run_agent_turn(
                pending["agent"], user_message, pending["interaction_id"], audio=audio
            )
            if new_id is None:
                await update_status(pending["task_id"], "completed", actor=pending["agent"])
                del _pending[chat_id]
            else:
                _pending[chat_id] = {
                    "agent": pending["agent"],
                    "interaction_id": new_id,
                    "task_id": pending["task_id"],
                    "task_description": pending.get("task_description", ""),
                }
            task = type(
                "PendingTask",
                (),
                {"id": pending["task_id"], "description": pending.get("task_description", "")},
            )()
            await _save_handoffs(handoffs, new_id, task)
            return text

    external_sales = entry_agent == "sales" and channel in {"whatsapp", "linkedin"}
    if external_sales:
        conversation = await get_conversation(conversation_key)
        if conversation and conversation.interaction_id:
            is_closing = _is_closing_message(user_message)
            already_closed = conversation.status == "closed"

            if is_closing:
                if already_closed:
                    # Söhbət artıq bağlanıb və müştəri YENƏ sadəcə salamlaşma/
                    # təşəkkürlə yazır — sonsuz nəzakət dövrü yaratmamaq üçün
                    # heç bir cavab GÖNDƏRMİRİK (tam sükut).
                    return ""
                await save_conversation(
                    conversation_key=conversation_key,
                    channel=channel,
                    agent="sales",
                    interaction_id=conversation.interaction_id,
                    task_id=conversation.task_id,
                    task_description=conversation.task_description,
                    status="closed",
                )
                return random.choice(_CLOSING_REPLIES)

            # Real mesajdır (closing deyil) — söhbət "bağlı" olsa belə, yenidən aç.
            text, new_id, handoffs = await _run_agent_turn(
                "sales",
                user_message,
                previous_id=conversation.interaction_id,
                external_sales=True,
                audio=audio,
            )
            text = _strip_repeated_greeting(text)
            await save_conversation(
                conversation_key=conversation_key,
                channel=channel,
                agent="sales",
                interaction_id=new_id,
                task_id=conversation.task_id,
                task_description=conversation.task_description,
            )
            task = type(
                "ConversationTask",
                (),
                {"id": conversation.task_id, "description": conversation.task_description or ""},
            )()
            await _save_handoffs(handoffs, new_id, task)
            return text

    if entry_agent == "director":
        director_response = await call_agent("director", user_message, tools=DIRECTOR_TOOLS)
        call = _get_function_call(director_response)
        if call is None:
            return director_response.output_text or "Üzr istəyirəm, cavab hazırlaya bilmədim."

        if call.name != "delegate_task":
            return await _handle_director_tool_call(call, chat_id)

        agent = call.arguments["agent"]
        task_type = call.arguments["task_type"]
        task = call.arguments["task"]
        source_agent = "director"
    else:
        agent = entry_agent
        task_type = "other"
        task = user_message
        source_agent = "external"

    db_task = await create_task(
        task_type=task_type,
        target_agent=agent,
        description=task,
        source_agent=source_agent,
    )

    text, new_id, handoffs = await _run_agent_turn(agent, task, external_sales=external_sales, audio=audio)

    if new_id:
        if not external_sales:
            _pending[chat_id] = {
                "agent": agent,
                "interaction_id": new_id,
                "task_id": db_task.id,
                "task_description": task,
            }
        if external_sales:
            await save_conversation(
                conversation_key=conversation_key,
                channel=channel,
                agent="sales",
                interaction_id=new_id,
                task_id=db_task.id,
                task_description=task,
            )
    else:
        await update_status(db_task.id, "completed", actor=agent)

    await _save_handoffs(handoffs, new_id, db_task)

    return text