## Summary

What changed and why. Link related issues.

## Checklist

- [ ] App starts and touched endpoints respond (`/docs` + curl)
- [ ] No secrets, tokens, wallet numbers, or personal data committed
- [ ] Money stays integer kopecks (float RUB only at the API boundary)
- [ ] Limit checks remain server-side, before any provider call
- [ ] Payments go through shared `execute_payment()` / `execute_showcase_payment()`
- [ ] Docs updated (README / docs/ if behavior or config changed)
