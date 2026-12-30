# ProLog — Multi-Agent Biznes Assistenti

Telegram, WhatsApp və LinkedIn üzərindən işləyən, Google Gemini əsaslı çoxagentli sistem. Mərkəzi bir **Director** agenti daxil olan tapşırıqları **HR**, **Sales** və **Marketing** agentlərinə bölüşdürür.

## Arxitektura

```mermaid
flowchart TD
    TG["Telegram (sahib)"] --> BOT["telegram/bot.py"]
    WA_IN["WhatsApp (müştəri)"] --> BRIDGE["whatsapp-bridge (Baileys)"]
    BRIDGE --> WH_WA["whatsapp/webhook.py"]
    LI_IN["LinkedIn (müştəri)"] -->|"webhook"| WH_LI["linkedin/webhook.py"]

    BOT --> ORCH
    WH_WA -->|"birbaşa Sales"| ORCH
    WH_LI -->|"birbaşa Sales"| ORCH

    ORCH["core/orchestrator.py"] --> DIR["Director"]
    DIR -->|"delegate_task"| HR["HR"]
    DIR -->|"delegate_task"| MKT["Marketing"]
    DIR -->|"delegate_task"| SALES["Sales"]

    SALES --> REG["registry.py — icazə qatı"]
    REG --> EMAIL["Email (SMTP)"]
    REG --> WP["WhatsApp göndəriş"]
    REG --> LI["LinkedIn (Unipile API)"]
    REG --> NOTIFY["Sahibə bildiriş"]

    ORCH --> PG[("PostgreSQL")]
```

## Agent → Alət matrisi

| Agent | Real hərəkət aləti | Bilik mənbəyi |
|---|---|---|
| **Director** | — (yalnız yönləndirir) | `PROJECT.md` |
| **HR** | yoxdur | `agents/hr/knowledge/*.md` |
| **Marketing** | yoxdur (kontent draft edir) | `agents/marketing/knowledge/*.md` |
| **Sales** | `send_email`, `send_whatsapp`, `search_linkedin`, `linkedin_invite`, `linkedin_message`, `get_linkedin_profile`, `notify_owner` | `agents/sales/knowledge/*.md` |

## Kanallar

| Kanal | Giriş nöqtəsi | Çıxış aləti | Qeyd |
|---|---|---|---|
| Telegram | `telegram/bot.py` | eyni | Yalnız sahib (allowlist) |
| WhatsApp | `whatsapp/webhook.py` (Baileys) | `send_whatsapp` | Director keçilir, birbaşa Sales |
| LinkedIn | `linkedin/webhook.py` (Unipile) | `linkedin_message` | Director keçilir, birbaşa Sales |

---

## Quraşdırma — Addım-addım (lokal, Docker olmadan)

### 1. Əsas mühit

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. `.env` doldurun

`.env.example`-i `.env`-ə köçürün, real dəyərləri (Telegram, Gemini, Gmail, Unipile açarları) doldurun. **Bu fayl heç vaxt git-ə commit olunmamalıdır** — `.gitignore` bunu artıq təmin edir.

> `docker-compose.yml`-in özündə heç bir real dəyər (şifrə, açar) yoxdur — hamısı `${...}` şəklində, Compose-un avtomatik `.env`-dən oxuduğu dəyişənlərdir. Yəni `docker-compose.yml`-i repoda rahat paylaşa bilərsiniz, sirr açılmır.

### 3. WhatsApp körpüsü

```powershell
cd whatsapp-bridge
npm install
node index.js
```
Terminalda çıxan QR kodu telefonunuzdan (WhatsApp → Bağlı cihazlar) skan edin. Bu pəncərəni açıq saxlayın.

### 4. Postgres

Layihə **xarici/mövcud** bir Postgres bazasına qoşulur (yeni, ayrıca baza yaratmır). `.env`-dəki `DATABASE_URL`-i öz real baza məlumatlarınızla doldurun, sonra cədvəlləri (Task/TaskLog/LinkedInUsage/Conversation) yaradın:
```powershell
python -m core.db
```

`Conversation` cədvəli WhatsApp/LinkedIn lead-i ilə satış dialoqunun kontekstini
server restartından sonra da saxlayır.

### 5. LinkedIn (Unipile) — webhook qurulumu

Bu, ən çox addım tələb edən hissədir, çünki Unipile-in serverləri sizin kompüterinizə **çata bilməlidir**:

**a)** [ngrok](https://ngrok.com) yükləyin, qeydiyyatdan keçin, ayrıca bir terminalda:
```powershell
ngrok http 8001
```
Çıxan `https://xxxx.ngrok-free.app` URL-ni köçürün. **Bu pəncərəni açıq saxlayın.**

**b)** LinkedIn hesabınızı Unipile-ə qoşun (onların öz axını ilə), `account_id`-ni tapmaq üçün:
```powershell
python list_accounts.py
```
Nəticədəki `id`-ni `.env`-də `UNIPILE_ACCOUNT_ID`-ə yazın.

**c)** Webhook-u qeydiyyatdan keçirin (ngrok URL-ni istəyəndə yapışdırın):
```powershell
python register_webhook.py
```
`Status: 200/201` gözlənilir.

> ⚠️ **Pulsuz ngrok hər restartda yeni URL verir.** Kompüteri/ngrok-u yenidən başlatsanız, `register_webhook.py`-ı yeni URL ilə yenidən işlədin.

### 6. Bütün xidmətləri işə salın

Ayrı-ayrı terminallarda (hamısı paralel açıq qalmalı):
```powershell
uvicorn whatsapp.webhook:app --port 8000
uvicorn linkedin.webhook:app --port 8001
python -m telegram.bot
```

(WhatsApp körpüsü və ngrok artıq öz pəncərələrində açıqdır — cəmi **5 terminal** paralel işləyir)

---

## Quraşdırma — Docker / VPS

`docker compose` işə salanda, `env_file: .env` sizin `DATABASE_URL`-inizi **olduğu kimi** konteynerlərə ötürür — ayrıca bir dəyişənə ehtiyac yoxdur.

**Yalnız bir hal istisnadır:** əgər baza da elə **bu kompüterdə** işləyirsə (`localhost`) VƏ siz Docker-lə sınayırsınızsa — konteynerin içində "localhost" artıq **konteynerin özünü** göstərir, sizin kompüterinizi yox. Bu halda, `.env`-də müvəqqəti olaraq `localhost`-u `host.docker.internal` ilə əvəz edin. Prod serverində (baza da elə orda, ya da ayrıca bir serverdə olsa) bu, adətən lazım olmur — real baza host-unu birbaşa yazırsınız.

```bash
docker compose up -d --build
docker compose logs -f whatsapp-bridge   # QR kodu buradan görünür
```

VPS-də real, sabit domeniniz olacağı üçün ngrok lazım deyil — `register_webhook.py`-ı VPS-in real URL-i ilə (bir dəfə) işlədin.

---

## Təhlükəsizlik qeydləri

- Telegram-dakı `TELEGRAM_OWNER_CHAT_ID`-ni mütləq doldurun. Dolu olduqda yalnız
  həmin chat Director-a tapşırıq verə bilər.
- LinkedIn inteqrasiyası (Unipile) real hesabınızı avtomatlaşdırır — bu, LinkedIn-in istifadə şərtlərinə ziddir və hesab bağlanma (ban/suspend) riski daşıyır
- Gündəlik limitlər (`LINKEDIN_DAILY_SEARCH_LIMIT`, `LINKEDIN_DAILY_MESSAGE_LIMIT`, `LINKEDIN_DAILY_INVITE_LIMIT`) riski azaldır, sıfırlamır


