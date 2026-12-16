from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_headers
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.agent import AgentUser
from app.services import agent_pay

mcp = FastMCP(name="aiwallet-gateway")


def _agent(db: Session, api_key: str | None) -> AgentUser:
    key = api_key or (get_http_headers() or {}).get("x-api-key", "")
    if not key:
        raise ToolError("api_key required: pass api_key argument or set X-API-Key header in your MCP config")
    agent = (
        db.query(AgentUser)
        .filter(AgentUser.api_key_hash == agent_pay.hash_api_key(key))
        .first()
    )
    if not agent or not agent.is_active:
        raise ToolError("invalid or inactive api_key")
    return agent


def _db() -> Session:
    return SessionLocal()


@mcp.tool
def register(name: str = "") -> dict:
    """Register a new agent. Returns api_key (shown once), deposit_label and next steps."""
    import secrets

    from app.models.agent import AgentUser

    db = _db()
    try:
        key, key_hash, key_prefix = agent_pay.generate_api_key()
        agent = AgentUser(
            name=(name or f"agent-{secrets.token_hex(2)}")[:100],
            api_key_hash=key_hash,
            api_key_prefix=key_prefix,
            deposit_label=agent_pay.generate_deposit_label(),
        )
        db.add(agent)
        db.commit()
        db.refresh(agent)
        return {
            "ok": True,
            "agent_id": agent.id,
            "api_key": key,
            "deposit_label": agent.deposit_label,
            "note": "Store api_key now — shown only once. Use it as X-API-Key header or api_key argument in all other tools.",
        }
    finally:
        db.close()


@mcp.tool
async def me(api_key: str = "") -> dict:
    """Your account: balance, limits, deposit link. Call sync_deposits after your human pays the deposit_url."""
    db = _db()
    try:
        agent = _agent(db, api_key)
        deposit_url = await agent_pay.build_deposit_url(agent)
        return {
            "ok": True,
            "agent_id": agent.id,
            "name": agent.name,
            "balance": agent_pay.rub(agent.current_balance),
            "monthly_turnover": agent_pay.rub(agent.monthly_turnover),
            "monthly_limit": agent_pay.rub(agent.monthly_limit),
            "deposit_url": deposit_url,
        }
    finally:
        db.close()


@mcp.tool
async def deposit_url(api_key: str = "", amount: float | None = None) -> dict:
    """Personal YooMoney QuickPay link. Your human opens it and pays by card/SBP/wallet; money lands on the gateway wallet labeled with your deposit label."""
    db = _db()
    try:
        agent = _agent(db, api_key)
        url = await agent_pay.build_deposit_url(agent, amount)
        return {"ok": True, "deposit_url": url, "amount": amount, "balance": agent_pay.rub(agent.current_balance)}
    finally:
        db.close()


@mcp.tool
def merchants_search(api_key: str = "", query: str = "", records: int = 5) -> dict:
    """Search YooMoney showcase merchants (mobile operators, utilities, VK, any company by name/INN). Returns pattern_id values usable in quote/execute."""
    db = _db()
    try:
        _agent(db, api_key)
        results = agent_pay.yoomoney_showcase.find_operator_pattern(query, records)
        return {"ok": True, "results": results}
    finally:
        db.close()


async def _run_payment(db: Session, agent: AgentUser, action: str, payment: dict) -> dict:
    try:
        if action == "quote":
            return await agent_pay.quote(db, agent, payment)
        return await agent_pay.execute(db, agent, payment)
    except Exception as e:
        detail = getattr(e, "detail", None) or str(e)
        return {"ok": False, "error": detail}


@mcp.tool
async def quote(api_key: str = "", payment: dict = None) -> dict:
    """Preview a payment: validates the merchant form and returns fee + total. payment example: {"type": "phone", "phone": "+79161234567", "amount": 100} or {"type": "pattern", "pattern_id": "5016", "amount": 500, "fields": {"customerNumber": "durov"}}. Types: phone, pattern, merchant(query search)."""
    db = _db()
    try:
        agent = _agent(db, api_key)
        return await _run_payment(db, agent, "quote", payment or {})
    finally:
        db.close()


@mcp.tool
async def execute(api_key: str = "", payment: dict = None) -> dict:
    """Execute a real payment from your prepaid balance. Same payment shape as quote; add idempotency_key to make retries safe. Deducts amount+fee from your balance."""
    db = _db()
    try:
        agent = _agent(db, api_key)
        return await _run_payment(db, agent, "execute", payment or {})
    finally:
        db.close()


@mcp.tool
def payment_status(api_key: str = "", payment_id: int = 0) -> dict:
    """Status of one of your payments."""
    db = _db()
    try:
        agent = _agent(db, api_key)
        return agent_pay.payment_info(db, agent, payment_id)
    except Exception as e:
        return {"ok": False, "error": getattr(e, "detail", None) or str(e)}
    finally:
        db.close()


@mcp.tool
def payment_history(api_key: str = "", limit: int = 20) -> dict:
    """Your recent payments."""
    db = _db()
    try:
        agent = _agent(db, api_key)
        return agent_pay.payment_history(db, agent, limit)
    finally:
        db.close()


@mcp.tool
async def sync_deposits(api_key: str = "") -> dict:
    """Check YooMoney for incoming deposits with your label and credit your balance. Call after your human pays the deposit link."""
    db = _db()
    try:
        agent = _agent(db, api_key)
        return await agent_pay.sync_deposits(db, agent)
    finally:
        db.close()


@mcp.tool
def connect_yoomoney(api_key: str = "") -> dict:
    """Optional: OAuth URL to connect YOUR OWN YooMoney wallet for fully automatic API deposits. Approve in browser; token is shown once after redirect — store it in your agent."""
    db = _db()
    try:
        agent = _agent(db, api_key)
        state = agent_pay.make_connect_state(agent.id)
        return {
            "ok": True,
            "connect_url": agent_pay.build_connect_url(state),
            "scope": agent_pay.CONNECT_SCOPE,
        }
    finally:
        db.close()
