# API Reference

Interactive docs: Swagger UI at `/docs`, OpenAPI at `/openapi.json`.

Discovery: `/.well-known/agent-payments.json`, `GET /pay/info`.

Auth models:
- **Wallet owner** — `Authorization: Bearer <JWT>` (24h, obtained via Tinkoff ID callback).
- **AI agent** — `X-API-Key: aiw_…` header (or `api_key` argument for MCP tools).

## Wallet owner (JWT)

| Method & path | Description |
|---|---|
| `GET /auth/login` | Redirect to Tinkoff ID (503 if credentials unset) |
| `GET /auth/callback?code=` | OAuth callback → creates/updates user → returns `{access_token, user_id, name, kyc_level}` |
| `GET /payments/balance` | Live YooMoney balance + per-operation limit |
| `GET /payments/history?records=10` | YooMoney operations (records clamped 1–100) |
| `POST /payments/make` | `{to, amount, comment}` — p2p transfer; anonymous limits enforced |
| `GET /payments/showcase/search?query=` | YooMoney showcase merchant search |
| `GET /payments/showcase/form/{pattern_id}` | Merchant form structure |
| `POST /payments/topup/mobile` | `{phone, amount, operator?}` — mobile top-up via showcase |
| `POST /agent/command` | `{command}` — natural-language payment via local LLM |

## Agent gateway (X-API-Key)

| Method & path | Description |
|---|---|
| `POST /pay/register` | `{name?}` → `{api_key (shown once), api_key_prefix, next_steps}` |
| `GET /pay/info` | Integration manifest (fees, limits, sequence) |
| `GET /pay/merchants?query=` | Showcase search → pattern_ids |
| `POST /pay/quote` | Validate payment, return fee/total (no money moves) |
| `POST /pay/execute` | `{type: phone\|pattern\|merchant, amount, …, idempotency_key?}` — pays from prepaid balance |
| `GET /pay/me` | Balance, limits, deposit label/URL |
| `GET /pay/deposit-url?amount=` | Personal QuickPay deposit link |
| `POST /pay/deposits/sync` | Match incoming labeled deposits → credit balance (idempotent) |
| `GET /pay/history?limit=20` | Own payments (limit clamped 1–100) |
| `GET /pay/{payment_id}` | One payment status (own only) |
| `GET /pay/connect/yoomoney` | OAuth URL to connect agent's own wallet (token shown once, not stored) |
| `GET /pay/connect/callback?code=&state=` | HMAC-verified state (15 min TTL) → token exchange |

Payment body types:

```json
{"type": "phone",    "phone": "+79001234567", "amount": 100, "operator": "megafon"}
{"type": "pattern",  "pattern_id": "5016", "amount": 500, "fields": {"customerNumber": "…"}}
{"type": "merchant", "query": "VK", "amount": 250, "fields": {}}
```

`amount` must be finite and positive (NaN/Infinity rejected).

## Admin (JWT + ADMIN_USER_IDS allowlist; 503 when unset, 403 when not in list)

| Method & path | Description |
|---|---|
| `GET /admin/agents` | All agents with balances/prefixes |
| `POST /admin/deposits/confirm` | `{agent_id, amount_rub, note}` — manual credit (row-locked) |
| `GET /admin/payments?limit=50` | All gateway payments (limit clamped 1–200) |

## MCP server (`/mcp`, streamable HTTP)

Tools: `register`, `me`, `deposit_url`, `merchants_search`, `quote`, `execute`, `payment_status`, `payment_history`, `sync_deposits`, `connect_yoomoney`. Every tool except `register` takes `api_key` (or `X-API-Key` header). `register` returns the key once.

## YooMoney OAuth (gateway owner)

| Method & path | Description |
|---|---|
| `GET /yoomoney/auth` | Auto-submitting form → YooMoney authorization |
| `GET /yoomoney/callback` | Exchanges `code` → token, stores in `app_settings` |
| `GET /yoomoney/status` | Config flags + token preview (first 10 / last 6 chars) |
