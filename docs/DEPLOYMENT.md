# Deployment

## Topology

The intended production shape is a single host with:

- **nginx** as TLS terminator and path router (the app can live under a sub-path via `--root-path`),
- **PostgreSQL 16** (native service or Docker),
- **Ollama** on `127.0.0.1:11434` for the LLM agent,
- the app bound to `127.0.0.1` only (`APP_HOST=127.0.0.1` — the default).

## Steps (native)

1. PostgreSQL: create DB and user matching `DATABASE_URL`.
2. `python -m venv venv && pip install -r requirements.txt`.
3. `cp .env.example .env`; generate secrets:

   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"   # SECRET_KEY
   ```

4. Register your YooMoney OAuth app at <https://yoomoney.ru/myservices/new>:
   - Redirect URI must **exactly** match `YOOMONEY_REDIRECT_URI`,
   - bare-IP redirect URIs are rejected by the registration form,
   - scope notes: re-authorizing the app annuls previously granted permissions; the default `payment-p2p.limit(30,40000)` scope caps p2p payments at 40 000 ₽/day.
5. Authorize: open `GET /yoomoney/auth` → approve → token stored in DB. Verify via `GET /yoomoney/status`.
6. Run under the sub-path (example `/wallet/`):

   ```bash
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --root-path /wallet
   ```

## nginx fragment

```nginx
location /wallet/ {
    proxy_pass http://127.0.0.1:8000/;     # trailing slash strips the prefix
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

TLS termination with a real certificate (e.g. Let's Encrypt) is expected; add HSTS and standard hardening headers at the proxy layer. Direct exposure of port 8000 is not intended — the app binds to loopback.

## systemd unit (sketch)

```ini
[Unit]
Description=aiwallet gateway
After=network.target postgresql.service

[Service]
WorkingDirectory=/srv/aiwallet
User=aiwallet
EnvironmentFile=/srv/aiwallet/.env
ExecStart=/srv/aiwallet/venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --root-path /wallet
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

## Docker

`docker compose up --build` starts PostgreSQL 16 + the app (loopback-published). `docker compose --profile ollama up` also starts Ollama. Change every `CHANGE_ME` in `docker-compose.yml` / `.env` before use. Note the in-container app also binds loopback inside its container network — publish it via the compose `ports` mapping or front it with your own TLS proxy.

## Post-deploy checklist

- [ ] `DEBUG=false`, `APP_HOST=127.0.0.1`
- [ ] Fresh `SECRET_KEY` (64 hex), DB password not the example one
- [ ] `CORS_ORIGINS` set to your frontend origin(s)
- [ ] `ADMIN_USER_IDS` set (else `/admin/*` returns 503 by design)
- [ ] TLS + HSTS at the proxy
- [ ] `GET /yoomoney/status` shows `token_configured: true`
- [ ] Backups scheduled for the database (it holds balances + the OAuth token)
