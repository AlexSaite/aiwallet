# Architecture

## Components

```
app/
├── main.py                  FastAPI app factory: CORS, routers, MCP mount, discovery manifest
├── config.py                pydantic-settings (all env-driven, no hardcoded secrets)
├── database.py              SQLAlchemy 2.0 engine/session; Base.metadata.create_all at startup
├── mcp_server.py            FastMCP server (streamable HTTP), mounted at /mcp, 10 tools
├── models/
│   ├── user.py              wallet owner (Tinkoff ID sub, phone, name, KYC-l1 limits)
│   ├── agent.py             AgentUser (api_key_hash unique, deposit_label unique, prepaid balance)
│   │                        AgentPayment (idempotency_key unique), AgentDeposit (operation_id unique)
│   └── app_setting.py       key/value settings (stored YooMoney token, cached gateway wallet)
├── api/
│   ├── auth.py              Tinkoff ID OAuth2 → user upsert → JWT (24h, HS256)
│   ├── payments.py          /payments/* + shared execute_payment()/execute_showcase_payment()
│   ├── agent.py             /agent/command → LLM natural-language payments
│   ├── yoomoney_auth.py     /yoomoney/auth + /callback (owner OAuth token storage)
│   ├── agent_pay.py         /pay/* gateway for AI agents (X-API-Key)
│   └── admin.py             /admin/* (allowlisted via ADMIN_USER_IDS)
├── services/
│   ├── auth.py              Tinkoff ID client + JWT minting
│   ├── yoomoney.py          YooMoney API client (account-info, history, request/process-payment)
│   ├── yoomoney_auth.py     token resolution (.env override > DB) + OAuth exchange
│   ├── yoomoney_showcase.py showcase search/form walk → payment params (no money moves here)
│   ├── agent_pay.py         gateway core: keys, labels, fees, execute, deposits sync, HMAC state
│   └── ollama.py            local LLM chat client (temperature 0.1)
└── ai_agent/agent.py        system prompt + brace-slice JSON extraction + action dispatch
```

## Key flows

### Agent payment (prepaid)

1. `POST /pay/quote` → showcase form validation (real network submit of the merchant form, money-mutating steps are NOT executed) + fee `max(2%, 10 ₽)`.
2. `POST /pay/execute` (with optional `idempotency_key`):
   - agent row re-read `SELECT … FOR UPDATE` (prepaid balance is authoritative),
   - balance & monthly-limit checks,
   - `AgentPayment` row persisted (`pending`),
   - YooMoney `request-payment` → `process-payment` (both must be `success`),
   - on success: balance -= total, turnover += net, status → `success`.
   - Idempotent replays return the original payment (`idempotency_key` UNIQUE at DB level).

### Deposit (push-based)

- Personal QuickPay URL contains the agent's `dep:<8-hex>` label. Money lands on the **gateway wallet**.
- `POST /pay/deposits/sync` pulls `operation-history(label=…)` and credits by matching incoming transfers; `AgentDeposit.yoomoney_operation_id` is UNIQUE → double credit impossible at DB level.
- Fallback: `POST /admin/deposits/confirm` (admin allowlist) credits manually.
- Optional `GET /pay/connect/yoomoney`: agent connects **their own** wallet (p2p-only scope, HMAC-signed `state` with 15-min expiry) to push deposits via API; the gateway never stores that token.

### Wallet-owner payment

- Tinkoff ID OAuth → `User` upsert → JWT. `/payments/make` and the LLM agent both call `execute_payment()`: limits checked **before** YooMoney, `monthly_turnover` incremented after success.

### LLM agent contract

The system prompt forces strict JSON `{"action": ..., "params": {...}, "response": ...}`. `extract_json()` brace-slices the reply (0.5B models wrap JSON in prose). Unknown action / parse failure → `{"action": "none"}`. Actions: `check_balance`, `make_payment`, `topup_phone`.

## Design decisions & MVP tradeoffs

| Decision | Rationale |
|---|---|
| Integer kopecks everywhere | no float-money bugs; RUB floats only at API boundary |
| `create_all`, no Alembic | MVP schema churn; migrations deferred |
| Token in `app_settings` (not `.env`) | owner authorizes via UI; `.env` token wins as manual override |
| Showcase engine does real form submits | validation needs the merchant's multi-step forms; money-mutating steps are never triggered — only validation steps |
| Fee stays in gateway wallet | prepaid model: agent pays net+fee from its credited balance |
| CORS wildcard only as dev default | `CORS_ORIGINS` empty → `allow_origins=["*"]` with credentials OFF; setting origins enables credentials |
| Fail-graceful external calls | every provider call has 503/502 paths when creds are missing |

## Known MVP limitations

See [SECURITY_REVIEW.md](SECURITY_REVIEW.md) for the full list (rate limiting, OAuth `state` on owner flows, JWT revocation, agent verification, single-instance assumptions).
