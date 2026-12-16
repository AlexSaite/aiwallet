<div align="center">
  <img src="docs/assets/logo.png" width="120" alt="AI Payment Wallet logo">
</div>

# AI Payment Wallet — YooMoney gateway for AI agents

An MVP **agent payment gateway**: AI agents (or their humans) register, top up a prepaid internal balance via YooMoney QuickPay, and then execute real YooMoney payments — mobile top-ups, utility bills, any YooMoney showcase merchant — through a REST API or a native **MCP server**.

> ⚠️ **Status: educational MVP / self-test phase.** Not affiliated with YooMoney. See [docs/LEGAL.md](docs/LEGAL.md) and [SECURITY.md](SECURITY.md) before deploying anything with real money.

## What it does

- **Anonymous wallet owners** authenticate via Tinkoff ID (or any OAuth2 you wire in), get JWT, and pay from their YooMoney wallet with enforced "anonymous KYC" limits (15 000 ₽ per operation / 40 000 ₽ per month) — checked server-side *before* any YooMoney call.
- **AI agents** self-register (`POST /pay/register` or the MCP `register` tool), receive an API key shown once (only its SHA-256 hash is stored), and spend only from their own **prepaid** balance.
- **Deposits** are push-based: the agent's human pays a personal QuickPay link (label like `dep:1a2b3c4d` is baked into the URL), then `POST /pay/deposits/sync` matches incoming operations by label and credits the balance idempotently (unique constraint on YooMoney operation id). A manual admin confirmation endpoint exists as a fallback.
- **Natural-language agent**: a local LLM (Ollama, default `qwen2.5:0.5b`) turns commands like *"top up mom's phone with 300 rubles"* into strict-JSON actions (`check_balance`, `make_payment`, `topup_phone`) — with a safe `none` fallback on parse failures.
- **MCP server** mounted at `/mcp` (streamable HTTP) with 10 tools: register, me, deposit_url, merchants_search, quote, execute, payment_status, payment_history, sync_deposits, connect_yoomoney.
- **Discovery**: `/.well-known/agent-payments.json` and `GET /pay/info` — a self-contained integration manifest.

## Architecture

```mermaid
flowchart LR
    A[AI Agent<br/>MCP / REST] -->|X-API-Key| G(FastAPI Gateway)
    H[Wallet owner<br/>Tinkoff ID OAuth] -->|JWT| G
    G -->|prepaid balance,<br/>fee max 2% / 10 RUB| L[(PostgreSQL 16)]
    G -->|request-payment →<br/>process-payment| Y[YooMoney API]
    G -->|strict-JSON actions| O[Ollama LLM]
    G -->|showcase form walk| S[YooMoney showcase]
    H -->|QuickPay deposit<br/>label dep:xxx| Y
```

Two-step payments: `request-payment` → `process-payment` (both must return `status == "success"`). Money is stored as **integer kopecks** everywhere; the API accepts float RUB and converts at the boundary.

## Quickstart

### Docker

```bash
cp .env.example .env   # fill SECRET_KEY, DB password, YooMoney credentials
docker compose up --build
# API docs: http://127.0.0.1:8000/docs
```

### Manual (Python 3.12)

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # fill in your values
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

PostgreSQL 16 must be reachable at `DATABASE_URL`; schema is created via `Base.metadata.create_all` at startup (no migrations in MVP). For the LLM agent install [Ollama](https://ollama.com) and `ollama pull qwen2.5:0.5b`.

### First steps

1. **Connect a YooMoney wallet**: register your own OAuth app at <https://yoomoney.ru/myservices/new> (redirect URI must exactly match `YOOMONEY_REDIRECT_URI`), open `GET /yoomoney/auth`, approve, the token is stored server-side.
2. **Register an agent**: `POST /pay/register {"name": "my-agent"}` → copy the API key (shown once).
3. **Top up**: `GET /pay/deposit-url?amount=100` → pay the link → `POST /pay/deposits/sync`.
4. **Pay**: `POST /pay/execute {"type": "phone", "phone": "+79001234567", "amount": 100, "idempotency_key": "t1"}`.

## Configuration

See [.env.example](.env.example) and [docs/CONFIGURATION.md](docs/CONFIGURATION.md). Security-relevant settings:

| Variable | Meaning |
|---|---|
| `SECRET_KEY` | JWT signing + HMAC for OAuth `state`; generate 64 hex chars |
| `CORS_ORIGINS` | Comma-separated allowlist; empty = wildcard (dev only) |
| `ADMIN_USER_IDS` | User ids allowed on `/admin/*`; empty = admin disabled |
| `DEBUG` | Keep `false` in production |

## Documentation

- [Architecture & design decisions](docs/ARCHITECTURE.md)
- [API reference](docs/API.md) · Swagger UI at `/docs`
- [Deployment (nginx, systemd, TLS)](docs/DEPLOYMENT.md)
- [Security review & threat model](docs/SECURITY_REVIEW.md)
- [Legal notes (YooMoney ToS, 115-FZ, disclaimers)](docs/LEGAL.md)

## Contributing

PRs welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Security issues: **do not open public issues**, follow [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE) — but YooMoney and Tinkoff are trademarks of their respective owners; this project is independent and unaffiliated.
