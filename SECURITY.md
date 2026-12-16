# Security Policy

## Supported versions

This is an MVP in active development. Only the latest commit on `main` is supported.

## Reporting a vulnerability

**Do not open a public GitHub issue for security reports.**

Use GitHub's [private vulnerability reporting](../../security/advisories/new) for this repository. Include:

- affected endpoint/file and reproduction steps,
- impact assessment,
- any exploit preconditions (credentials, deployment specifics).

You will get a response within a reasonable time for a non-commercial project — there is no SLA and no bounty.

## Deployment safety expectations

This codebase is an educational MVP. Before pointing it at real money, at minimum:

1. Generate a fresh `SECRET_KEY` (64 hex chars) and never reuse it.
2. Set `CORS_ORIGINS`, `DEBUG=false`, `APP_HOST=127.0.0.1` behind a TLS-terminating proxy.
3. Set `ADMIN_USER_IDS` — otherwise `/admin/*` endpoints answer `503` (disabled).
4. Read [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) — it lists known limitations (rate limiting, OAuth `state` on the owner-auth flows, JWT revocation, agent verification) that you must address for any public deployment.

## Scope

- In scope: `app/` code, default configuration, documented deployment recipes.
- Out of scope: YooMoney / Tinkoff ID platform-side issues (report to the providers), your own misconfigured deployments.
