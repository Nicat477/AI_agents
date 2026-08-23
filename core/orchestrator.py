from core.llm_client import call_agent, submit_tool_result
from core.integrations.registry import tools_for_agent, execute_tool, can_use
from core.task_store import create_task, update_status

DELEGATE_TOOL = [
    {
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
            "aiddir. HR yalnız DAXİLİ kadr işləri üçündür."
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
]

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

_pending: dict[int, dict] = {}


def _get_function_call(interaction):
    for step in interaction.steps:
        if getattr(step, "type", None) == "function_call":
            return step
    return None


async def _run_agent_turn(agent: str, message: str, previous_id: str | None = None, max_steps: int = 10):
    tools = tools_for_agent(agent) + [CONFIRMATION_TOOL]
    response = await call_agent(agent, message, tools=tools, previous_interaction_id=previous_id)

    for _ in range(max_steps):
        call = _get_function_call(response)

        if call is None:
            return response.output_text or "Cavab hazırlaya bilmədim.", response.id

        if call.name == "request_confirmation":
            return call.arguments["question"], response.id

        if not can_use(agent, call.name):
            return "⚠️ Bu əməliyyat üçün icazən yoxdur.", None

        result = await execute_tool(call.name, call.arguments)
        response = await submit_tool_result(agent, response.id, call.name, call.id, result, tools=tools)

    return (
        response.output_text
        or "Bu axtarış bir neçə addım tələb etdi, texniki addım limitinə çatdım — "
           "tapdığım siyahı NATAMAM ola bilər. 'Davam et' yazsanız, qaldığım "
           "yerdən (cursor-dan) davam edərəm."
    ), response.id


async def handle_task(user_message: str, chat_id, entry_agent: str = "director") -> str:
    if user_message.strip().lower() in RESET_COMMANDS:
        _pending.pop(chat_id, None)
        return "✅ Söhbət sıfırlandı — yeni mövzu ilə yaza bilərsiniz."

    if entry_agent == "director" and any(m in user_message.lower() for m in NEW_TASK_MARKERS):
        _pending.pop(chat_id, None)
    else:
        pending = _pending.get(chat_id)
        if pending:
            text, new_id = await _run_agent_turn(
                pending["agent"], user_message, pending["interaction_id"]
            )
            if new_id is None:
                await update_status(pending["task_id"], "completed", actor=pending["agent"])
                del _pending[chat_id]
            else:
                _pending[chat_id] = {
                    "agent": pending["agent"],
                    "interaction_id": new_id,
                    "task_id": pending["task_id"],
                }
            return text

    if entry_agent == "director":
        director_response = await call_agent("director", user_message, tools=DELEGATE_TOOL)
        call = _get_function_call(director_response)
        if call is None:
            return director_response.output_text or "Üzr istəyirəm, cavab hazırlaya bilmədim."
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

    text, new_id = await _run_agent_turn(agent, task)

    if new_id:
        _pending[chat_id] = {"agent": agent, "interaction_id": new_id, "task_id": db_task.id}
    else:
        await update_status(db_task.id, "completed", actor=agent)

    return text