# Legal Notes

**This document is not legal advice.** It records the compliance considerations the authors are aware of. Consult a qualified lawyer before operating anything similar commercially, especially in payment services.

## Affiliation & trademarks

- This project is **not affiliated with, endorsed by, or connected to** YooMoney (JSC "YooMoney"), Tinkoff Bank (Tinkoff ID), or Ollama.
- "YooMoney", "ЮMoney", "Tinkoff" and related marks are trademarks of their respective owners, used here solely for factual reference to the APIs the project integrates with.
- Users must register **their own** applications with these providers and comply with their terms of service, including app-registration requirements (exact redirect URI match, scope limits such as `payment-p2p.limit(30,40000)`).

## Russia-specific regulatory notes (informational)

- **115-ФЗ (AML/CFT)**: e-money providers (including YooMoney) apply identification tiers. This MVP deliberately mirrors the "anonymous" tier in its own server-side limits — 15 000 ₽ per operation and 40 000 ₽ monthly turnover — checked **before** any provider call. Passing those checks does not make the deployment compliant as a payment agent/агент по приёму платежей; acting as an intermediary for third parties triggers additional obligations (agent agreements, reporting) that are **out of scope** of this MVP.
- **152-ФЗ (personal data)**: the app stores minimal PII — the identity-provider subject id, optionally name and phone returned by the OAuth flow, plus agent names and transaction metadata. Operators are responsible for lawful grounds, retention, and security of that data in their deployment.
- **PCI DSS**: not applicable to this codebase — no card data is ever stored or transmitted by the app; all payment execution goes through the YooMoney API with the wallet owner's OAuth token.

## Money & custody model

- The agent gateway is **prepaid**: agents can only spend balances explicitly credited to them; the fee (`max(2%, 10 ₽)`) is retained by the gateway wallet. In effect the operator holds other parties' money between deposit and spend — a custody arrangement that is regulated in most jurisdictions. For the MVP this is acceptable only in a closed, self-hosted, personal-test setting.
- "Wallet-Connect" (agent connecting **its own** wallet) never stores the agent's token on the gateway — the token is displayed once and kept by the agent.

## License

The code is licensed under the [MIT License](../LICENSE). Third-party trademarks belong to their owners. The project ships **as is**, without warranty of any kind (see LICENSE) — including fitness for handling real funds.

## Excluded third-party materials

Presentation templates, standards PDFs, and other third-party documents with unclear redistribution licenses are deliberately excluded from the repository.
