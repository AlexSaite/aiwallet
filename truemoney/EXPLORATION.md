# TrueMoney Voice Payments — Exploration & Feasibility

**Продукт:** голосовой платёжный виджет — *"Send Joe Rogan 500 baht"* с голосовым подтверждением по индивидуальной кодовой фразе.
**Дата:** 2026-10 · **Автор:** [владелец прототипа] · **Статус:** exploration завершён, POC-ready

---

## 1. Цель

Перенести проверенную агентно-платёжную архитектуру (см. aiwallet, YooMoney) на рельсы **TrueMoney** (Таиланд / ЮВА) с уникальным UX-слоем: **voice-driven payments + voice approval**.

---

## 2. Исследованные источники и находки

| # | Источник | Что это | Ключевое |
|---|----------|---------|----------|
| 1 | truemoney-developer-docs.vercel.app | **Официальная документация TrueMoney Cambodia** | Digital Payment (Online/Retail, Mini-App) + **Wallet-on-File**: OAuth2 Bearer + RS512 подписи, staging-окружение, partner callbacks |
| 2 | …/wallet-on-file/account-linking | Account Linking | `POST /wof/deeplink/request` → deeplink/QR → юзер подтверждает в приложении TrueMoney → **webhook `link_wallet` с `user_token`** (encrypted, с expire_in) |
| 3 | …/wallet-on-file/overview | Wallet-on-File | Токенизированные платежи по сохранённому кошельку — «card-on-file» для e-wallet: **одобрил один раз → плати по токену** |
| 4 | github.com/imzers/truemoney-wallet-php | **Таиланд**, партнёрский API (PHP, 49★) | Create Payment, **Transfer Balance**, Check Payment Status; креды: client_id/secret/token/shopcode/appname от truemoney.com/partner; sandbox работает только в бангкокские офисные часы |
| 5 | pkg.go.dev/ATTHDEV/TrueWallet-API | **Неофициальный** API личного кошелька (Go, 2019, MIT) | Login → GetOtp → ConfirmOtp → ReferenceToken; **GetBalance, GetTransaction/GetActivities, GetProfile, GetLastTransfer(phone, money), TopupMoney(cashcard)** — p2p-переводы по номеру телефона и история |
| 6 | developer.2c2p.com — sdk-method-true-money-wallet | **Официальный PGW SDK 2C2P** (Таиланд + ЮВА) | Payment Token API → `PaymentCode("TRUEMONEY")` + accountNo → proceedTransaction → deep-link в приложение TrueMoney для авторизации → Transaction Status Inquiry |
| 7 | en.wikipedia.org/wiki/TrueMoney + публичные данные | Рынок | 2003 г., CP Group / Ascend Group; e-money лицензии почти во всех странах ЮВА (TH, VN, KH, MM, ID, PH); партнёры **Google и Alipay**; ~1000 сотрудников; Ascend Money — первый финтех-единорог Таиланда (Ant Group); **27M+ пользователей кошелька в Таиланде** (по данным компании) |

### Вывод по ландшафту
- **Wallet-on-File (KH-docs)** — архитектурно идеален для агентов: linking с согласия юзера → `user_token` → charge без повторного UI. Это «card-on-file для кошельков».
- **2C2P PGW** — официальная мерчант-рельса Таиланда: наш gateway регистрируется как мерчант, принимает платежи от кошельков (deep-link auth — человек подтверждает в приложении, что и нужно для voice-approval-фолбэка).
- **Партнёрский API Таиланда (PHP-либа)** — p2p Transfer Balance по номеру телефона: рельса для «send Joe 500 baht» → phone.
- **Неофициальные API личного кошелька (Go/PHP-обёртки)** — доказывают техническую осуществимость p2p/balance/history, но **запрещены для production** (ToS, риск блокировки). Только для POC/эксплорации.

---

## 2.1 Пресс-мониторинг (корпоративный momentum)

| Дата | Событие | Источник | Значение для нас |
|------|---------|----------|------------------|
| 15 окт 2026 | **DriveWealth × TrueMoney**: инвестиции в акции США для **30 млн** пользователей кошелька — от 30 THB, дробные акции, stock-rewards за повседневные покупки | Business Wire / DriveWealth / Yahoo Finance | Кошелёк уже расширяется за пределы платежей; агент-инвестор — следующая ступень. Число «30M+ users» — из пресс-релиза |
| окт 2026 | **Money Buddy + Hyper-Personalization** на CP Innovation Exposition 2026: Data & AI выбирают сервисы и советы (главный экран, уведомления, слой советов) — consent-first, responsible AI | BangkokBizNews, SiamRath, everydaymarketing.co | У TrueMoney уже есть ИИ-ассистент в приложении; **голосовые платежи — недостающий слой** |
| окт 2026 | CEO Ascend Money (Monsinee Nakapanant): **PaymentTech Culture + AI → кошелёк эволюционирует в «финансового помощника»**; база **32 млн** пользователей | BangkokBizNews | Прямое совпадение с нашим тезисом — мы приносим исполняемую версию этого видения |
| 2024 | **Ascend Money × AWS AI**: fraud prevention, AML, разработка сервисов | everydaymarketing.co | ИИ-инфраструктура уже используется — интеграционная зрелость |
| заявка | **Ascend Bank** (лицензия BOT в процессе): wallet → financial growth platform | SiamRath, everydaymarketing.co | Тренд «больше, чем платежи» — агентные платежи усиливают позиционирование |
| 30 окт 2025 | **BOT «Your Data»**: переносимость фин-данных (вкл. e-Money) поэтапно 2027–2029 | Bank of Thailand | Consent-first дизайн нашего voice-виджета точно ложится в регуляторный тренд |

**Вывод:** публичная траектория TrueMoney (AI-ассистент, инвестиции, банк, data-portability) подтверждает: голосовое агентное платежное решение — следующий логичный продукт, и ниша в ЮВА на момент исследования свободна (проверено поиском: анонсов voice/agent payments от TrueMoney нет; глобально agentic commerce движется через Visa×ChatGPT и x402).

---

## 3. Архитектура голосового виджета

```
[Пользователь] ──🎙 "Send Joe Rogan 500 baht"
      │
      ▼
[Voice Widget] ──STT (th/en)──► NLU: intent=send_money, recipient="Joe Rogan", amount=500, currency=THB
      │
      ▼
[Resolution] contacts/agenda → Joe Rogan = +66 8x xxx xxxx (confidence ≥ 0.9, иначе уточнение)
      │
      ▼
[Policy] баланс · лимиты (per-txn/daily) · blacklist · anti-fraud score
      │
      ▼
[TTS Readback] «Отправить 500 бат Джо Рогану, +66 8х…? Произнесите кодовую фразу: <challenge>»
      │
      ▼
[Voice Approval] challenge-response: пользователь произносит фразу с nonce-словом из challenge
      │
      ▼
[Execute] → рельса (см. §4) → TTS/чат-подтверждение + receipt
```

### 3.1 Кодовая фраза — дизайн безопасности

Проблема «просто да» в голосе: replay-атаки, TTS-инъекции, deepfake, случайные согласия. Дизайн:

1. **Enrollment**: пользователь записывает персональную фразу (≥ 12 слогов, включает 2 личных nonce-слова); хранится **salted hash** (не аудио); опционально — voiceprint embedding (биометрия) как второй фактор.
2. **Per-transaction challenge**: система генерирует nonce (например, «purple tiger 47») и просит произнести фразу **с этим nonce**. Replay невозможен: nonce одноразовый, привязан к txn_id.
3. **Deepfake-защита**: nonce произносится TTS в момент запроса → заранее записанный клон голоса его не знает; опционально voiceprint matching (порог).
4. **Лимиты**: voice-approvable только до N THB/транзакцию и M THB/день; сверх — фолбэк в приложение TrueMoney (push-подтверждение).
5. **Audit**: каждая фраза хранится как hash + confidence-score, привязана к txn_id и nonce.

### 3.2 Рельсы исполнения (production)

| Сценарий | Рельса | Комментарий |
|---|---|---|
| «Send <contact> 500 baht» (p2p на телефон) | Партнёрский API TH: Transfer Balance по номеру | нужен статус партнёра TrueMoney TH |
| Оплата мерчанту/сервису | 2C2P PGW: Payment Token → TRUEMONEY channel → deep-link auth (фолбэк-подтверждение юзером в приложении) | официальный, SEA-wide |
| Регулярные платежи агента | **Wallet-on-File**: linking один раз → charge по `user_token` | KH-docs; требует партнёрства с TrueMoney KH/TH |
| Депозит баланса платформы | 2C2P charge / bank transfer + матчинг по reference | аналог QuickPay-label из aiwallet |
| ❌ POC-p2p через неофициальный API | ATTHDEV/TrueWallet-API | только эксплорация, в production запрещён |

---

## 4. Финансовая модель (млн THB, FMI-style, проверено кодом — 7/7 checks)

Драйверы: агенты 300 → 3 000 → 12 000; платежей/агент/мес 6 → 14 → 20; средний чек 250 → 350 THB; комиссия max(1.5%, 5 THB).

| | Год 1 | Год 2 | Год 3 |
|---|---|---|---|
| Транзакции | 21 600 | 504 000 | **2 880 000** |
| Выручка, млн THB | 0,11 | 2,52 | **15,12** |
| TPV, млн THB | 5 | 151 | **1 008** |
| EBITDA, млн THB | −1,11 | **+0,12 (break-even)** | **+6,60** |

Оценка: in-house build ≈ 4,5 млн THB (**4,4× дороже ask**); 10% по 5× выручки Y2 = **$37K**; 10% по ДКФ (45%, exit 3×) = **$37K**. **Ask: $30 000** — ниже всех методов.

---

## 5. Риски и меры

| Риск | Мера |
|---|---|
| Неофициальные API (ToS) | в production не используются; только официальные рельсы (§3.2) |
| Voice spoofing / deepfake | per-txn nonce-challenge + опц. voiceprint + лимиты + фолбэк в app |
| STT-ошибки в именах | resolution по контактам с confidence-порогом, TTS-readback обязателен |
| Регуляторика (BOT, e-money) | идти через партнёрскую программу TrueMoney, не в обход |
| Фрод | anti-fraud score, device binding, velocity limits |

## 6. Roadmap

1. **POC (2–3 нед.)**: voice widget → STT/NLU → mock-рельса → challenge-approval. Демо на телефоне.
2. **Partner track**: заявка truemoney.com/partner (TH) + обсуждение WoF (KH-docs как референс интеграции).
3. **Pilot**: WoF linking + charge, voice-approvable лимиты, 50–100 бета-пользователей.
4. **Scale**: MCP/REST для агентных платформ ЮВА (6 стран лицензий TrueMoney).
