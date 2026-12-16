# Security Review & Threat Model

Scope: code on `main` at initial publication. Method: manual code review of all `app/` modules + automated pattern scan for secrets/PII across the repository + dependency review. Severity scale: **C**ritical / **H**igh / **M**edium / **L**ow.

## 1. What the code does right

| Practice | Where |
|---|---|
| JWT decode pins the algorithm (`algorithms=[settings.ALGORITHM]`) | `app/api/payments.py::get_current_user` |
| API keys are `secrets.token_urlsafe(32)`, stored **hash-only** (SHA-256), prefix kept for display | `app/services/agent_pay.py` |
| OAuth `state` for agent-wallet connect is HMAC-signed, expiry-checked, `compare_digest` | `app/services/agent_pay.py::make/parse_connect_state` |
| Deposit idempotency enforced at DB level (`yoomoney_operation_id` UNIQUE); payment replay protection via `idempotency_key` UNIQUE | `app/models/agent.py` |
| Prepaid model: agents can only spend credited balance; limits checked server-side **before** provider calls | `app/api/payments.py`, `app/services/agent_pay.py::execute` |
| Money as integer kopecks; amounts validated finite & positive (NaN/Inf rejected) | models, pydantic validators |
| No raw SQL anywhere (SQLAlchemy ORM only) → SQL injection N/A | all services |
| Outbound URLs are constants (https, hardcoded hosts) → no user-driven SSRF | `yoomoney*.py`, `ollama.py` |
| Secrets only via environment; none hardcoded in code | `app/config.py` |
| Row-level locking (`SELECT … FOR UPDATE`) on every balance mutation | payments/agent_pay/admin |
| Admin endpoints disabled (503) unless `ADMIN_USER_IDS` is configured | `app/api/admin.py::require_admin` |

## 2. Findings

### Fixed in this pass (published code)

| ID | Severity | Finding | Fix applied |
|---|---|---|---|
| F-1 | **H** | `/admin/*` was reachable by **any** registered user → arbitrary balance credit to any agent (privilege escalation) | `require_admin` dependency: `ADMIN_USER_IDS` allowlist, 503 when unset |
| F-2 | **H** | Balance/turnover mutations were read-modify-write → concurrent `execute` calls could double-spend (real payments both sent, ledger corrupted) | `with_for_update()` row locks in `execute_payment`, `execute_showcase_payment`, gateway `execute`, `sync_deposits`, `confirm_deposit` |
| F-3 | **H** | CORS `allow_origins=["*"]` together with `allow_credentials=True` (any origin echoed with credentials) | `CORS_ORIGINS` setting: wildcard only as dev default with credentials OFF; explicit origins enable credentials |
| F-4 | M | `records`/`limit` query params unbounded → memory/latency amplification | clamped: history 1–100, admin payments 1–200, gateway history 1–100 |
| F-5 | M | Pydantic v2 allows NaN/Infinity by default for `float` → 500s and garbage into limit math | `field_validator` finite-positive on all request amounts + same check in service layer (MCP path) |
| F-6 | L | `DEBUG` defaulted `true`, `APP_HOST` defaulted `0.0.0.0` | defaults now `false` / `127.0.0.1` |

### Known limitations — open TODO backlog (prioritized)

| ID | Severity | Finding | Recommended direction |
|---|---|---|---|
| T-1 | **H** | No rate limiting anywhere; `POST /pay/register` & MCP `register` are unauthenticated → DB flooding; showcase/quote endpoints proxy `yoomoney.ru` synchronously → amplification from the gateway IP | per-IP + per-key limiter (e.g. `slowapi`), email/captcha for agent registration |
| T-2 | **M** | Owner OAuth flows (`/auth/callback`, `/yoomoney/callback`) do not validate `state` → login-CSRF class; any visitor re-running `/yoomoney/auth` **replaces** the stored gateway token (annuls the owner's grant — lockout, not theft) | bind `state` to a session/owner; require admin JWT to start re-authorization |
| T-3 | **M** | JWT: 24 h TTL, no `iat`/`jti`, no revocation/logout | short TTL + refresh, denylist by `jti` |
| T-4 | **M** | `python-jose` 3.5.0 — CVE-2024-33663/33664 lineage; library activity is low (HS256-pinned usage here avoids the algorithm-confusion class) | migrate to PyJWT |
| T-5 | **M** | Deposit labels are 8 hex chars (32 bits), no HMAC binding | HMAC label scheme (label = HMAC(SECRET_KEY, agent_id)) or longer random; detect mismatched-credit attempts |
| T-6 | **M** | Error surfaces leak raw exception text (`{e}`, provider responses) to clients/MCP | log full detail server-side, return generic messages + correlation id |
| T-7 | L | No audit log for admin actions (manual credits are stored with a `manual:` op-id, but not who/when beyond DB timestamps) | dedicated audit table |
| T-8 | L | PII (owner name/phone, Tinkoff `sub`) stored plaintext; no at-rest guidance | field-level encryption or full-disk/backup encryption, data-retention policy |
| T-9 | L | No migrations (`create_all`) — schema drift risk on upgrades | adopt Alembic when schema stabilizes |
| T-10 | L | LLM agent executes payments from natural language without an explicit human-approval step (mitigated by per-op/month limits and prepaid balance) | optional confirm-before-execute mode |

## 3. Threat map

### 3.1 For developers / operators (STRIDE)

| Threat | Vector | Impact | Mitigation status |
|---|---|---|---|
| **S**poofing | Stolen agent API key / owner JWT | agent spends its balance; owner loses wallet control | keys hash-only + shown-once ✅; JWT 24 h no revocation ⚠️ T-3 |
| **S**poofing | OAuth code interception on owner flows | attacker binds *their* identity or steals grant | `state` missing on owner flows ⚠️ T-2; agent-connect flow protected ✅ |
| **T**ampering | Balance ledger corruption via concurrent writes | double-spend, lost updates | row locks ✅ (F-2); DB unique constraints on deposits/idempotency ✅ |
| **T**ampering | Malicious MCP client sends `NaN`/huge amounts | 500s, math abuse | finite-positive validators ✅ (F-5) |
| **R**epudiation | "I didn't credit/execute that" | disputed ledger | payments/deposits persisted with op-ids ✅; admin audit log missing ⚠️ T-7 |
| **I**nformation disclosure | Verbose errors, debug tracebacks, `token_preview` | provider details, infra hints | DEBUG off by default ✅; generic-error refactor pending ⚠️ T-6 |
| **I**nformation disclosure | DB compromise | OAuth token, PII, balances | documented at-rest gap ⚠️ T-8 |
| **D**enial of service | register flooding, showcase proxy loops, unbounded params | DB growth, provider IP reputation | params clamped ✅; rate limiting pending ⚠️ T-1 |
| **E**levation of privilege | non-admin hits `/admin/*` | arbitrary balance credit | allowlist gate ✅ (F-1); keep `ADMIN_USER_IDS` small |

### 3.2 For users (wallet owners & agent owners)

| You are… | Risk | What protects you | What you must do |
|---|---|---|---|
| Wallet owner | Your YooMoney grant is replaced by someone re-authorizing the app | — (T-2 open) | don't share the instance URL publicly; re-authorize if payments stop working |
| Wallet owner | Agent executes unexpected payments from your wallet | 15 000 ₽/op & 40 000 ₽/month hard caps, checked before YooMoney | monitor `/payments/history`; keep the LLM model small & local |
| Agent owner | Your API key leaks | key shown once, stored hash-only | store it in a secret manager; rotate by deactivating + re-registering |
| Agent owner | A "deposit" appears that you didn't make | label matching (32-bit label, T-5) | verify deposits on the YooMoney statement; report mismatches |
| Everyone | Bug in MVP loses money | prepaid model caps agent exposure at credited balance | treat as experimental; keep balances small |

### 3.3 Trust boundaries

```
[Internet] ──TLS──> [nginx] ──> [FastAPI gateway] ──> [(PostgreSQL)]
                                    │        │
                              X-API-Key   Bearer JWT
                                    │        │
                              [AI agents]  [Owner browser]
Gateway → YooMoney API / showcase: server-side only, fixed https endpoints, gateway's own token.
Agents → gateway: no direct provider access, prepaid balance only.
MCP clients → /mcp: same X-API-Key model (or api_key argument).
```

## 4. Secrets & PII handling (repository hygiene)

- `.env` is git-ignored and **never** committed; `.env.example` contains placeholders only.
- The pre-publication audit found and removed: a real YooMoney wallet number in local `deposit_link.*` files (replaced with a placeholder wallet), a server domain in local docs (replaced with `your-domain.example`), and real personal names in the research branch materials (anonymized).
- `pitch_v2/`, `truemoney/`, `UNIDO_standards.pdf`, workspace tooling are excluded from the published tree (see `.gitignore`).
- Run your own scan before pushing anything new:

  ```bash
  git ls-files | xargs grep -nE "4100[0-9]{8,14}|\+7[0-9 ()-]{10,}|hopto\.org|eyJ[A-Za-z0-9_-]{10,}\." || echo CLEAN
  ```
