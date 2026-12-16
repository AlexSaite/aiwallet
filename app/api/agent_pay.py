import secrets

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.agent import AgentUser
from app.services import agent_pay
from app.services.yoomoney_auth import YooMoneyAuthService

router = APIRouter(prefix="/pay", tags=["agent-gateway"])
yoomoney_auth = YooMoneyAuthService()


def get_agent(
    x_api_key: str = Header(default=""),
    db: Session = Depends(get_db),
) -> AgentUser:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header")
    agent = (
        db.query(AgentUser)
        .filter(AgentUser.api_key_hash == agent_pay.hash_api_key(x_api_key))
        .first()
    )
    if not agent or not agent.is_active:
        raise HTTPException(status_code=403, detail="Invalid or inactive API key")
    return agent


class RegisterRequest(BaseModel):
    name: str = ""


@router.post("/register", status_code=201)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    name = (body.name or f"agent-{secrets.token_hex(2)}")[:100]
    key, key_hash, key_prefix = agent_pay.generate_api_key()
    agent = AgentUser(
        name=name,
        api_key_hash=key_hash,
        api_key_prefix=key_prefix,
        deposit_label=agent_pay.generate_deposit_label(),
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return {
        "agent_id": agent.id,
        "name": agent.name,
        "api_key": key,
        "api_key_prefix": agent.api_key_prefix,
        "note": "Store the api_key now — it is shown only once.",
        "next_steps": "GET /pay/info describes the full integration sequence.",
    }


@router.get("/info")
def info():
    return agent_pay.build_info_manifest()


class PaymentRequest(BaseModel):
    amount: float
    type: str
    phone: str | None = None
    operator: str | None = None
    pattern_id: str | None = None
    query: str | None = None
    fields: dict | None = None
    idempotency_key: str | None = None


@router.get("/merchants")
async def merchants(
    query: str,
    records: int = 5,
    agent: AgentUser = Depends(get_agent),
):
    try:
        results = agent_pay.yoomoney_showcase.find_operator_pattern(query, records)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Showcase search failed: {e}")
    return {"results": results}


@router.post("/quote")
async def quote(body: PaymentRequest, agent: AgentUser = Depends(get_agent), db: Session = Depends(get_db)):
    return await agent_pay.quote(db, agent, body.model_dump(exclude_none=True))


@router.post("/execute")
async def execute(body: PaymentRequest, agent: AgentUser = Depends(get_agent), db: Session = Depends(get_db)):
    return await agent_pay.execute(db, agent, body.model_dump(exclude_none=True))


@router.get("/history")
def history(limit: int = 20, agent: AgentUser = Depends(get_agent), db: Session = Depends(get_db)):
    return agent_pay.payment_history(db, agent, limit)


@router.get("/me")
async def me(agent: AgentUser = Depends(get_agent), db: Session = Depends(get_db)):
    deposit_url = await agent_pay.build_deposit_url(agent)
    return {
        "agent_id": agent.id,
        "name": agent.name,
        "balance": agent_pay.rub(agent.current_balance),
        "monthly_turnover": agent_pay.rub(agent.monthly_turnover),
        "monthly_limit": agent_pay.rub(agent.monthly_limit),
        "deposit_label": agent.deposit_label,
        "deposit_url": deposit_url,
        "wallet_number": await agent_pay.get_gateway_wallet(),
    }


@router.get("/deposit-url")
async def deposit_url(
    amount: float | None = None,
    agent: AgentUser = Depends(get_agent),
):
    url = await agent_pay.build_deposit_url(agent, amount)
    return {"deposit_url": url, "amount": amount, "balance": agent_pay.rub(agent.current_balance)}


@router.get("/connect/yoomoney")
def connect_yoomoney(agent: AgentUser = Depends(get_agent)):
    if not yoomoney_auth.is_client_configured():
        raise HTTPException(status_code=503, detail="YooMoney app not configured on gateway")
    state = agent_pay.make_connect_state(agent.id)
    return {
        "connect_url": agent_pay.build_connect_url(state),
        "note": "Approve access for YOUR wallet. The token will be shown once after redirect — store it in your agent and use it to push p2p deposits with your deposit_label.",
        "scope": agent_pay.CONNECT_SCOPE,
    }


@router.get("/connect/callback")
async def connect_callback(code: str = None, state: str = None, error: str = None, db: Session = Depends(get_db)):
    agent_id = agent_pay.parse_connect_state(state or "")
    agent = db.query(AgentUser).filter(AgentUser.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    if error:
        raise HTTPException(status_code=400, detail=f"Authorization declined: {error}")
    if not code:
        raise HTTPException(status_code=400, detail="No authorization code")

    try:
        token_data = await yoomoney_auth.exchange_code(code)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Token exchange failed: {e}")
    access_token = token_data.get("access_token")
    if not access_token:
        raise HTTPException(
            status_code=400, detail=f"Token exchange failed: {token_data.get('error', 'unknown')}"
        )

    wallet = await agent_pay.fetch_wallet_for_token(access_token)
    if wallet:
        agent.wallet_number = wallet
        db.commit()

    return {
        "agent_id": agent.id,
        "connected_wallet": wallet,
        "access_token": access_token,
        "note": "Store this token in your agent now — it is shown only once. Use it to push p2p deposits to the gateway wallet with label " + agent.deposit_label,
        "scope": agent_pay.CONNECT_SCOPE,
    }


@router.get("/{payment_id}")
def payment_status(payment_id: int, agent: AgentUser = Depends(get_agent), db: Session = Depends(get_db)):
    return agent_pay.payment_info(db, agent, payment_id)


class SyncRequest(BaseModel):
    pass


@router.post("/deposits/sync")
async def deposits_sync(agent: AgentUser = Depends(get_agent), db: Session = Depends(get_db)):
    return await agent_pay.sync_deposits(db, agent)
