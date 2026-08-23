import subprocess


def send_mail(to: str, subject: str, body: str, caller_agent: str) -> str:
    """
    Yalnız sales çağıra bilər — bu, prompt-a yazılan bir 'qayda' deyil,
    kod səviyyəsində məcburi yoxlamadır. caller_agent parametrini
    orchestrator.py ötürür, model özü bunu spoof edə bilməz.
    """
    if caller_agent != "sales":
        raise PermissionError(f"agent '{caller_agent}' mail göndərə bilməz")

    message = f"To: {to}\nSubject: {subject}\n\n{body}"
    result = subprocess.run(
        ["himalaya", "message", "send"],
        input=message,
        text=True,
        encoding="utf-8",
        capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"himalaya send uğursuz oldu: {result.stderr}")
    return "mail_göndərildi"


# Modelin görəcəyi tool sxemi (function-calling üçün)
SEND_MAIL_TOOL = {
    "name": "send_mail",
    "description": "Konfiqurasiya olunmuş mailbox-dan email göndərir. Yalnız sales agenti istifadə edə bilər.",
    "input_schema": {
        "type": "object",
        "properties": {
            "to": {"type": "string"},
            "subject": {"type": "string"},
            "body": {"type": "string"},
        },
        "required": ["to", "subject", "body"],
    },
}

DELEGATE_TOOLS = [
    {
        "name": "delegate_to_hr",
        "description": "Tapşırığı HR agentinə ötür.",
        "input_schema": {
            "type": "object",
            "properties": {"task": {"type": "string"}},
            "required": ["task"],
        },
    },
    {
        "name": "delegate_to_sales",
        "description": "Tapşırığı Sales agentinə ötür.",
        "input_schema": {
            "type": "object",
            "properties": {"task": {"type": "string"}},
            "required": ["task"],
        },
    },
    {
        "name": "delegate_to_marketing",
        "description": "Tapşırığı Marketing agentinə ötür.",
        "input_schema": {
            "type": "object",
            "properties": {"task": {"type": "string"}},
            "required": ["task"],
        },
    },
]

# Bu, əsl icazə qatıdır: hər agentin LLM çağırışına YALNIZ öz siyahısındakı
# tool-lar verilir. Director/HR/Marketing-ə send_mail heç göndərilmir,
# yəni model onu "görə" belə bilmir — OpenClaw-dakı tools.deny-ın analoqu.
AGENT_TOOLS = {
    "director": DELEGATE_TOOLS,
    "hr": [],
    "sales": [SEND_MAIL_TOOL],
    "marketing": [],
}
