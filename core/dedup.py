"""Webhook-ların TƏKRAR gəlişinin (at-least-once redelivery) qarşısını alan
sadə, prosesdaxili "dedup" keşi.

Unipile/WhatsApp körpüsü kimi provayderlər bəzən EYNİ hadisəni bir neçə dəfə
göndərə bilər (məs. cavab gec qayıtsa). Bunun nəticəsi: eyni gələn mesaja
İKİ (və ya daha çox) fərqli LLM cavabı yaranır və müştəriyə iki ayrı mesaj
gedir. Bu modul, qısa müddət ərzində (default 30 saniyə) eyni açarlı hadisəni
YALNIZ BİR DƏFƏ emal etməyə imkan verir.
"""

import time

_DEDUP_WINDOW_SECONDS = 30
_recent_events: dict[str, float] = {}


def is_duplicate_event(key: str) -> bool:
    """Əgər `key` son `_DEDUP_WINDOW_SECONDS` ərzində artıq görülübsə True
    qaytarır (bu hadisəni EMAL ETMƏ). Əks halda açarı qeyd edib False
    qaytarır (bu hadisəni emal ET)."""
    now = time.time()
    # Köhnəlmiş qeydləri təmizlə.
    expired = [k for k, t in _recent_events.items() if now - t > _DEDUP_WINDOW_SECONDS]
    for k in expired:
        del _recent_events[k]

    if key in _recent_events:
        return True

    _recent_events[key] = now
    return False