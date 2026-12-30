import os
from datetime import date as date_type
from urllib.parse import unquote
import httpx
from dotenv import load_dotenv
from sqlalchemy import select

from core.db import async_session
from core.models import LinkedInUsage

load_dotenv()

UNIPILE_DSN = os.getenv("UNIPILE_DSN")
UNIPILE_API_KEY = os.getenv("UNIPILE_API_KEY")
UNIPILE_ACCOUNT_ID = os.getenv("UNIPILE_ACCOUNT_ID")

BASE_URL = f"https://{UNIPILE_DSN}/api/v1"
HEADERS = {"X-API-KEY": UNIPILE_API_KEY, "accept": "application/json"}


# ---------- Gündəlik limit izləmə (Postgres) ----------

DAILY_LIMITS = {
    "search": int(os.getenv("LINKEDIN_DAILY_SEARCH_LIMIT", "15")),
    "message": int(os.getenv("LINKEDIN_DAILY_MESSAGE_LIMIT", "30")),
    "invite": int(os.getenv("LINKEDIN_DAILY_INVITE_LIMIT", "10")),
}


async def _check_and_increment(action: str) -> tuple[bool, int, int]:
    today = str(date_type.today())
    limit = DAILY_LIMITS[action]
    column = f"{action}_count"

    async with async_session() as session:
        result = await session.execute(select(LinkedInUsage).where(LinkedInUsage.date == today))
        row = result.scalar_one_or_none()
        if row is None:
            row = LinkedInUsage(date=today)
            session.add(row)
            await session.flush()

        current = getattr(row, column)
        if current >= limit:
            return False, current, limit

        setattr(row, column, current + 1)
        await session.commit()
        return True, current + 1, limit


# ---------- Uydurma-linki qoruması ----------

_known_profile_urls: set[str] = set()


def _normalize_url(url: str) -> str:
    return url.split("?")[0].rstrip("/")


def is_known_profile_url(url: str) -> bool:
    return _normalize_url(url) in _known_profile_urls


# ---------- Axtarış ----------

SEARCH_SCHEMA = {
    "type": "function",
    "name": "search_linkedin",
    "description": (
        "LinkedIn-də insan axtarır. TAPILAN BÜTÜN insanları göstər, seçim edib "
        "gizlətmə. Sual artıq tapılmış insanlar haqqındadırsa, YENİDƏN axtarma. "
        "Gündəlik limit varsa, bunu istifadəçiyə AÇIQ de, uydurma nəticə göstərmə."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Axtarış açar sözləri"},
            "cursor": {"type": "string", "description": "Növbəti səhifə üçün. İlk axtarışda boş qoy."},
        },
        "required": ["query"],
    },
}


async def search_execute(args: dict) -> str:
    allowed, current, limit = await _check_and_increment("search")
    if not allowed:
        return f"⚠️ Günlük LinkedIn axtarış limiti ({limit}) doldu. Sabah davam edilə bilər."

    params = {"account_id": UNIPILE_ACCOUNT_ID, "limit": 25}
    if args.get("cursor"):
        params["cursor"] = args["cursor"]

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{BASE_URL}/linkedin/search",
            headers={**HEADERS, "content-type": "application/json"},
            params=params,
            json={"api": "classic", "category": "people", "keywords": args["query"]},
        )

    if resp.status_code >= 300:
        return f"❌ Axtarış xətası: {resp.text[:300]}"

    data = resp.json()
    items = data.get("items", [])
    if not items:
        return "Heç bir nəticə tapılmadı."

    lines = []
    for i, item in enumerate(items, 1):
        _known_profile_urls.add(_normalize_url(item["profile_url"]))
        headline = f" — {item['headline']}" if item.get("headline") else ""
        location = f" ({item['location']})" if item.get("location") else ""
        lines.append(f"{i}. {item['name']}{headline}{location}\n   ID: {item['id']}\n   {item['profile_url']}")

    output = f"[Bugünkü axtarış: {current}/{limit}]\n\n" + "\n\n".join(lines)
    if data.get("cursor"):
        output += f"\n\n[SİSTEM: daha çox nəticə var. Növbəti üçün cursor: {data['cursor']}]"
    return output


# ---------- Namizəd axtarışı (Director üçün: top N, cədvəl formatlı) ----------


async def search_candidates(role: str, region: str | None, count: int) -> tuple[list[dict], bool]:
    """Verilən vəzifə/bölgə üçün ən çoxu `count` nəfər tapır, lazım gəldikdə
    cursor ilə səhifələyir. Gündəlik axtarış limitinə çatanda tapılanla dayanır.
    Qaytarır: (nəticələr, limit_dolubmu). Nəticə formatı:
    [{name, headline, location, provider_id, profile_url}, ...]"""
    keywords = f"{role} {region}".strip() if region else role
    results: list[dict] = []
    cursor: str | None = None
    limit_hit = False

    while len(results) < count:
        allowed, _current, _limit = await _check_and_increment("search")
        if not allowed:
            limit_hit = True
            break  # gündəlik limit doldu — tapılanı qaytarırıq

        params = {"account_id": UNIPILE_ACCOUNT_ID, "limit": 25}
        if cursor:
            params["cursor"] = cursor

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{BASE_URL}/linkedin/search",
                headers={**HEADERS, "content-type": "application/json"},
                params=params,
                json={"api": "classic", "category": "people", "keywords": keywords},
            )
        if resp.status_code >= 300:
            break

        data = resp.json()
        items = data.get("items", [])
        if not items:
            break

        for item in items:
            _known_profile_urls.add(_normalize_url(item["profile_url"]))
            results.append(
                {
                    "name": item.get("name"),
                    "headline": item.get("headline"),
                    "location": item.get("location"),
                    "provider_id": item.get("id"),
                    "profile_url": item.get("profile_url"),
                }
            )
            if len(results) >= count:
                break

        cursor = data.get("cursor")
        if not cursor:
            break

    return results[:count], limit_hit


def _extract_slug(identifier_or_url: str) -> str:
    """URL-dən (və ya birbaşa username-dən) LinkedIn public identifier-i çıxarır.
    URL-lərdə qeyri-latın hərflər (ə, ö, ü və s.) %XX kimi kodlaşdırılmış gəlir —
    bunu decode edirik, əks halda Unipile 'unescaped_characters' xətası verir."""
    raw = identifier_or_url.rstrip("/").split("/")[-1].split("?")[0]
    return unquote(raw)


async def resolve_by_search(identifier_or_url: str) -> dict:
    """/users/{slug} kənar profillər üçün işləmirsə (Unipile bunu yalnız artıq
    tanınan kontaktlar üçün dəstəkləyir), ehtiyat yol: slug-dan ad çıxarıb
    LinkedIn axtarışında axtarır və profil URL-i uyğun gələni tapır."""
    slug = _extract_slug(identifier_or_url)
    guessed_name = slug.replace("-", " ").replace("_", " ").strip()
    target_normalized = _normalize_url(f"https://www.linkedin.com/in/{slug}")

    allowed, current, limit = await _check_and_increment("search")
    if not allowed:
        return {
            "ok": False,
            "status": "daily_limit",
            "body": f"Gündəlik LinkedIn axtarış limiti ({limit}) dolub. Sabah davam edilə bilər.",
            "identifier": slug,
        }

    params = {"account_id": UNIPILE_ACCOUNT_ID, "limit": 25}
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{BASE_URL}/linkedin/search",
            headers={**HEADERS, "content-type": "application/json"},
            params=params,
            json={"api": "classic", "category": "people", "keywords": guessed_name},
        )
    if resp.status_code >= 300:
        return {"ok": False, "status": resp.status_code, "body": resp.text[:500], "identifier": slug}

    items = resp.json().get("items", [])
    if not items:
        return {
            "ok": False,
            "status": "no_results",
            "body": f"'{guessed_name}' üçün axtarışda heç kim tapılmadı.",
            "identifier": slug,
        }

    for item in items:
        _known_profile_urls.add(_normalize_url(item["profile_url"]))
        if _normalize_url(item["profile_url"]) == target_normalized:
            return {"ok": True, "provider_id": item["id"], "name": item["name"], "headline": item.get("headline")}

    # Dəqiq URL uyğunluğu tapılmadı — adı ən çox oxşayan ilk nəticəni ehtiyatla təklif et.
    best = items[0]
    return {
        "ok": True,
        "provider_id": best["id"],
        "name": best["name"],
        "headline": best.get("headline"),
        "unverified": True,
    }


async def resolve_provider_id(identifier_or_url: str) -> dict:
    """LinkedIn profil URL-i və ya username-dən provider_id tapır
    (Director-in birbaşa bir profil verib 'yalnız bununla əlaqə saxla'
    dediyi hal üçün).

    Əvvəlcə birbaşa /users/{slug}-ı sınayır (əlaqədə olan kontaktlar üçün
    işləyir). Uğursuz olsa (404 Account not found kimi — Unipile bunu kənar
    profillər üçün dəstəkləmir), axtarış-əsaslı ehtiyat yola (resolve_by_search)
    keçir.

    Qaytarır: {"ok": True, "provider_id":..., "name":..., "headline":..., "unverified": bool}
           və ya {"ok": False, "status":.., "body":.., "identifier":..}
    """
    identifier = _extract_slug(identifier_or_url)

    async with httpx.AsyncClient(timeout=15) as client:
        try:
            resp = await client.get(
                f"{BASE_URL}/users/{identifier}",
                headers=HEADERS,
                params={"account_id": UNIPILE_ACCOUNT_ID},
            )
        except httpx.RequestError as e:
            return await resolve_by_search(identifier_or_url) or {
                "ok": False, "status": None, "body": str(e), "identifier": identifier
            }

    if resp.status_code >= 300:
        fallback = await resolve_by_search(identifier_or_url)
        if fallback["ok"]:
            return fallback
        return {
            "ok": False,
            "status": fallback["status"],
            "body": fallback["body"],
            "identifier": identifier,
        }

    data = resp.json()
    provider_id = data.get("provider_id") or data.get("id")
    if not provider_id:
        fallback = await resolve_by_search(identifier_or_url)
        if fallback["ok"]:
            return fallback
        return {
            "ok": False,
            "status": fallback["status"],
            "body": fallback["body"],
            "identifier": identifier,
        }

    _known_profile_urls.add(_normalize_url(f"https://www.linkedin.com/in/{identifier}"))
    name = data.get("name") or f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
    return {
        "ok": True,
        "provider_id": provider_id,
        "name": name or identifier,
        "headline": data.get("headline"),
    }


# ---------- Əlaqə sorğusu (invite) ----------

INVITE_SCHEMA = {
    "type": "function",
    "name": "linkedin_invite",
    "description": "LinkedIn-də kimə isə əlaqə sorğusu (invite) göndərir.",
    "parameters": {
        "type": "object",
        "properties": {
            "provider_id": {"type": "string", "description": "Axtarış nəticəsindəki 'ID' sahəsi"},
            "message": {"type": "string", "description": "Şəxsiləşdirilmiş qeyd (istəyə bağlı)"},
        },
        "required": ["provider_id"],
    },
}


async def invite_execute(args: dict) -> str:
    allowed, current, limit = await _check_and_increment("invite")
    if not allowed:
        return f"⚠️ Günlük LinkedIn əlaqə-sorğusu limiti ({limit}) doldu. Sabah davam edilə bilər."

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{BASE_URL}/users/invite",
            headers=HEADERS,
            data={
                "account_id": UNIPILE_ACCOUNT_ID,
                "provider_id": args["provider_id"],
                "message": args.get("message", ""),
            },
        )
    if resp.status_code < 300:
        return f"✅ Əlaqə sorğusu göndərildi. [{current}/{limit}]"
    return f"❌ Xəta ({resp.status_code}): {resp.text[:300]}"


# ---------- Mesaj ----------

MESSAGE_SCHEMA = {
    "type": "function",
    "name": "linkedin_message",
    "description": "Artıq əlaqədə olduğunuz şəxsə LinkedIn mesajı göndərir.",
    "parameters": {
        "type": "object",
        "properties": {
            "provider_id": {"type": "string", "description": "Axtarış/kontakt nəticəsindəki 'ID' sahəsi"},
            "text": {"type": "string"},
        },
        "required": ["provider_id", "text"],
    },
}


async def message_execute(args: dict) -> str:
    allowed, current, limit = await _check_and_increment("message")
    if not allowed:
        return f"⚠️ Günlük LinkedIn mesaj limiti ({limit}) doldu. Sabah davam edilə bilər."

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{BASE_URL}/chats",
            headers=HEADERS,
            data={
                "account_id": UNIPILE_ACCOUNT_ID,
                "text": args["text"],
                "attendees_ids": args["provider_id"],
            },
        )
    if resp.status_code < 300:
        return f"✅ Mesaj göndərildi. [{current}/{limit}]"
    return f"❌ Xəta ({resp.status_code}): {resp.text[:300]}"


# ---------- Tam profil ----------

PROFILE_SCHEMA = {
    "type": "function",
    "name": "get_linkedin_profile",
    "description": (
        "Bir şəxsin LinkedIn profilinin TAM məlumatını gətirir. Axtarış "
        "nəticəsindəki qısa headline kifayət etməyəndə bunu çağır."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "identifier": {"type": "string", "description": "public_identifier (məs. 'khayal99')"},
        },
        "required": ["identifier"],
    },
}


async def profile_execute(args: dict) -> str:
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{BASE_URL}/users/{args['identifier']}",
            headers=HEADERS,
            params={"account_id": UNIPILE_ACCOUNT_ID, "linkedin_sections": "*"},
        )
    if resp.status_code >= 300:
        return f"❌ Xəta ({resp.status_code}): {resp.text[:300]}"
    _known_profile_urls.add(_normalize_url(f"https://www.linkedin.com/in/{args['identifier']}"))
    return resp.text[:6000]