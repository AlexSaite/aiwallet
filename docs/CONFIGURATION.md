# Configuration Reference

All configuration comes from environment variables (pydantic-settings, `.env` file supported). Copy `.env.example` to `.env` and fill in real values.

## Required

| Variable | Example | Notes |
|---|---|---|
| `DATABASE_URL` | `postgresql://ai_wallet:pw@localhost:5432/ai_wallet` | PostgreSQL 16 |
| `SECRET_KEY` | 64 hex chars | JWT signing **and** HMAC for OAuth connect-state. Generate: `python -c "import secrets; print(secrets.token_hex(32))"` |

## YooMoney

| Variable | Notes |
|---|---|
| `YOOMONEY_TOKEN` | Manual override; **wins over** the DB-stored token. Usually left empty — authorize via `GET /yoomoney/auth` instead |
| `YOOMONEY_CLIENT_ID` / `YOOMONEY_CLIENT_SECRET` | From your app at yoomoney.ru/myservices/new |
| `YOOMONEY_REDIRECT_URI` | Must **exactly** match the app registration (bare IPs rejected) |
| `YOOMONEY_SCOPE` | Default: `account-info operation-history operation-details payment-p2p.limit(30,40000) payment-shop.limit(30,40000)`. Re-authorization annuls prior grants |

## Tinkoff ID (wallet-owner auth)

| Variable | Notes |
|---|---|
| `TINKOFF_CLIENT_ID` / `TINKOFF_CLIENT_SECRET` | Empty = `/auth/login` answers 503 (fail-graceful) |
| `TINKOFF_REDIRECT_URI` | e.g. `https://your-domain.example/wallet/auth/callback` |

## LLM agent

| Variable | Default | Notes |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama service |
| `OLLAMA_MODEL` | `qwen2.5:0.5b` | Any small instruct model; `temperature: 0.1` is hardcoded in the client |

## Gateway economics

| Variable | Default | Notes |
|---|---|---|
| `AGENT_FEE_PERCENT` | `2.0` | Fee = `max(percent, min)` |
| `AGENT_FEE_MIN_RUB` | `10` | Fee stays in the gateway wallet |

## Security hardening

| Variable | Default | Notes |
|---|---|---|
| `CORS_ORIGINS` | *(empty)* | Comma-separated origins. Empty → wildcard **without credentials** (dev only). Explicit list enables credentials |
| `ADMIN_USER_IDS` | *(empty)* | Comma-separated user ids; empty → `/admin/*` answers **503** (disabled). Get your id from `/auth/callback` response |
| `DEBUG` | `false` | FastAPI tracebacks on true — never in production |
| `APP_HOST` | `127.0.0.1` | Bind loopback; publish via proxy only |
| `APP_PORT` | `8000` | — |

## Server

`APP_HOST`, `APP_PORT`, `DEBUG` are read by the settings object; the run command (`uvicorn app.main:app --host … --root-path …`) is given in [DEPLOYMENT.md](DEPLOYMENT.md).
