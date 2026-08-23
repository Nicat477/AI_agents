import os
import re
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from core.integrations.linkedin_unipile import is_known_profile_url
SCHEMA = {
    "type": "function",
    "name": "send_email",
    "description": "Real email göndərir. Yalnız istifadəçi məzmunu açıq şəkildə təsdiqləyəndən sonra çağır.",
    "parameters": {
        "type": "object",
        "properties": {
            "to": {"type": "string"},
            "subject": {"type": "string"},
            "body": {"type": "string"},
        },
        "required": ["to", "subject", "body"],
    },
}

GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")

LINKEDIN_URL_RE = re.compile(r"https?://(?:www\.)?linkedin\.com/in/[^\s\)\]\"']+")


async def execute(args: dict) -> str:
    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        return "❌ Göndərilmədi. .env-də GMAIL_ADDRESS / GMAIL_APP_PASSWORD tapılmadı."

    found_urls = LINKEDIN_URL_RE.findall(args["body"])
    fake_urls = [u for u in found_urls if not is_known_profile_url(u)]
    if fake_urls:
        preview = "\n".join(fake_urls[:5])
        return (
            "❌ Göndərilmədi — bu email-də real axtarış nəticələrindən gəlməyən "
            f"(çox güman ki uydurma) LinkedIn linki(ləri) aşkarlandı:\n{preview}\n\n"
            "Yalnız real search_linkedin nəticələrindəki insanları email-ə daxil et."
        )

    msg = MIMEMultipart()
    msg["From"] = GMAIL_ADDRESS
    msg["To"] = args["to"]
    msg["Subject"] = args["subject"]
    msg.attach(MIMEText(args["body"], "plain", "utf-8"))

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            server.sendmail(GMAIL_ADDRESS, args["to"], msg.as_string())
        return "✅ Email göndərildi."
    except Exception as e:
        print(f"[SMTP xətası]: {e}")
        return f"❌ Göndərilmədi. Xəta: {e}"