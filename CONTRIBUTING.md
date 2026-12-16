# Contributing

Thanks for looking at this project! It is an educational MVP, so contributions that harden it are especially welcome.

## Development setup

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # fill SECRET_KEY + DATABASE_URL (PostgreSQL 16)
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Optional: Ollama at `localhost:11434` with the `qwen2.5:0.5b` model for the LLM agent (`ollama pull qwen2.5:0.5b`).

## Ground rules

- Money is **integer kopecks** in the database and service layer; float RUB only at the API boundary (`KOPECKS_PER_RUB` in `app/models/user.py`).
- Limit checks happen server-side **before** any YooMoney call — keep it that way.
- Payments always go through the shared `execute_payment()` / `execute_showcase_payment()` helpers in `app/api/payments.py` (both `/payments/*` and the AI agent use them).
- No migrations (`Base.metadata.create_all` at startup) — don't add Alembic without discussion.
- The LLM contract is strict JSON `{"action": ..., "params": {...}, "response": ...}` with a `none` fallback; changes must keep that parse-safe.
- No secrets in code, tests, logs, or docs. Configuration only via pydantic-settings / `.env`.

## Pull requests

1. Fork, create a branch from `main`.
2. Keep changes focused; one logical change per PR.
3. Verify the app starts and the touched endpoints respond (`/docs` + curl).
4. Describe what changed and why; link issues if any.
