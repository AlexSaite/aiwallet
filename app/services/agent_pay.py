import hashlib
import hmac
import math
import secrets
import time
from urllib.parse import urlencode

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.models.agent import AgentDeposit, AgentPayment, AgentUser
from app.models.app_setting import AppSetting
from app.services import yoomoney_showcase
from app.services.yoomoney import YooMoneyClient
from app.services.yoomoney_auth import resolve_token

yoomoney = YooMoneyClient()

CONNECT_SCOPE = "account-info payment-p2p.limit(30,40000)"
GATEWAY_WALLET_KEY = "gateway_wallet_number"


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    key = "aiw_" + secrets.token_urlsafe(32)
    return key, hash_api_key(key), key[:12]


def generate_deposit_label() -> str:
    return "dep:" + secrets.token_hex(4)


def compute_fee(net_kop: int) -> int:
    percent_fee = round(net_kop * settings.AGENT_FEE_PERCENT / 100)
    return max(percent_fee, round(settings.AGENT_FEE_MIN_RUB * 100))


def kop(rub: float) -> int:
    return round(rub * 100)


def rub(kop_value: int) -> float:
    return round(kop_value / 100, 2)


async def get_gateway_wallet() -> str:
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        row = db.query(AppSetting).filter(AppSetting.key == GATEWAY_WALLET_KEY).first()
        if row and row.value:
            return row.value
    finally:
        db.close()

    if not resolve_token():
        raise HTTPException(
            status_code=503,
            detail="YooMoney token not configured — cannot determine gateway wallet",
        )
    info = await yoomoney.account_info()
    wallet = info.get("account")
    if not wallet:
        raise HTTPException(status_code=502, detail=f"Cannot read gateway wallet: {info}")

    db = SessionLocal()
    try:
        row = db.query(AppSetting).filter(AppSetting.key == GATEWAY_WALLET_KEY).first()
        if row:
            row.value = wallet
        else:
            db.add(AppSetting(key=GATEWAY_WALLET_KEY, value=wallet))
        db.commit()
    finally:
        db.close()
    return wallet


async def build_deposit_url(agent: AgentUser, amount_rub: float | None = None) -> str:
    wallet = await get_gateway_wallet()
    params = {
        "receiver": wallet,
        "quickpay-form": "shop",
        "targets": f"Пополнение баланса AI-агента {agent.name}",
        "label": agent.deposit_label,
    }
    if amount_rub:
        params["sum"] = f"{amount_rub:.2f}"
    return f"https://yoomoney.ru/quickpay/confirm.xml?{urlencode(params)}"


def prepare_payment(request: dict) -> dict:
    ptype = request.get("type")
    amount = request.get("amount")
    if amount is None:
        raise ValueError("amount is required")
    amount = float(amount)
    if not math.isfinite(amount) or amount <= 0:
        raise ValueError("amount must be a finite positive number")

    if ptype == "phone":
        phone = request.get("phone")
        if not phone:
            raise ValueError("phone is required for type=phone")
        prepared = yoomoney_showcase.prepare_topup_payment(
            str(phone), float(amount), request.get("operator") or None
        )
        return {
            "merchant_ref": f"phone:{request.get('operator') or 'auto'}:{phone}",
            "title": f"Мобильный платёж {phone}",
            "payment_params": prepared["payment_params"],
        }

    if ptype == "pattern":
        pattern_id = request.get("pattern_id")
        if not pattern_id:
            raise ValueError("pattern_id is required for type=pattern")
        prepared = yoomoney_showcase.prepare_pattern_payment(
            pattern_id, float(amount), request.get("fields") or None
        )
        return {
            "merchant_ref": f"pattern:{pattern_id}",
            "title": prepared.get("title") or f"Pattern {pattern_id}",
            "payment_params": prepared["payment_params"],
        }

    if ptype == "merchant":
        query = request.get("query")
        if not query:
            raise ValueError("query is required for type=merchant")
        matches = yoomoney_showcase.find_operator_pattern(str(query), records=1)
        if not matches:
            raise ValueError(f"No showcase merchant found for query: {query}")
        pattern_id = matches[0]["id"]
        prepared = yoomoney_showcase.prepare_pattern_payment(
            pattern_id, float(amount), request.get("fields") or None
        )
        return {
            "merchant_ref": f"merchant:{pattern_id}:{query}",
            "title": prepared.get("title") or matches[0].get("title") or str(pattern_id),
            "payment_params": prepared["payment_params"],
        }

    raise ValueError("type must be one of: phone, pattern, merchant")


def _payment_dict(p: AgentPayment, agent: AgentUser) -> dict:
    return {
        "payment_id": p.id,
        "status": p.status,
        "kind": p.kind,
        "merchant_ref": p.merchant_ref,
        "amount": rub(p.amount_net_kop),
        "fee": rub(p.fee_kop),
        "total": rub(p.amount_total_kop),
        "balance": rub(agent.current_balance),
        "yoomoney_operation_id": p.yoomoney_operation_id,
        "error": p.error,
    }


async def quote(db: Session, agent: AgentUser, body: dict) -> dict:
    try:
        prepared = prepare_payment(body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Showcase request failed: {e}")

    amount = kop(float(body["amount"]))
    fee = compute_fee(amount)
    total = amount + fee
    return {
        "ok": True,
        "merchant_title": prepared["title"],
        "merchant_ref": prepared["merchant_ref"],
        "amount": rub(amount),
        "fee": rub(fee),
        "total": rub(total),
        "balance": rub(agent.current_balance),
        "balance_sufficient": agent.current_balance >= total,
    }


async def execute(db: Session, agent: AgentUser, body: dict) -> dict:
    agent = (
        db.query(AgentUser).filter(AgentUser.id == agent.id).with_for_update().first()
        or agent
    )
    idem = body.get("idempotency_key")
    if idem:
        existing = (
            db.query(AgentPayment)
            .filter(AgentPayment.idempotency_key == idem, AgentPayment.agent_id == agent.id)
            .first()
        )
        if existing:
            return {"ok": True, "deduplicated": True, **_payment_dict(existing, agent)}

    try:
        prepared = prepare_payment(body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Showcase request failed: {e}")

    net = kop(float(body["amount"]))
    fee = compute_fee(net)
    total = net + fee

    if agent.current_balance < total:
        raise HTTPException(
            status_code=402,
            detail=f"insufficient_balance: need {rub(total)}, have {rub(agent.current_balance)} — top up via deposit_url",
        )

    if agent.monthly_turnover + net > agent.monthly_limit:
        raise HTTPException(
            status_code=400,
            detail=f"Monthly limit exceeded ({rub(agent.monthly_limit)} RUB)",
        )

    if not resolve_token():
        raise HTTPException(status_code=503, detail="YooMoney token not configured")

    payment = AgentPayment(
        agent_id=agent.id,
        kind=body.get("type"),
        merchant_ref=prepared["merchant_ref"],
        amount_net_kop=net,
        fee_kop=fee,
        amount_total_kop=total,
        status="pending",
        idempotency_key=idem,
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    try:
        request_result = await yoomoney.request_payment_params(prepared["payment_params"])
        if request_result.get("status") != "success":
            detail = request_result.get("error") or "Payment request failed"
            if request_result.get("ext_action_description"):
                detail += f" ({request_result['ext_action_description']})"
            if request_result.get("ext_action_uri"):
                detail += f" — resolve at {request_result['ext_action_uri']}"
            raise HTTPException(status_code=400, detail=detail)

        process_result = await yoomoney.process_payment(request_result["request_id"])
        if process_result.get("status") != "success":
            detail = process_result.get("error") or "Payment confirmation failed"
            raise HTTPException(status_code=400, detail=detail)
    except HTTPException as e:
        payment.status = "failed"
        payment.error = e.detail
        db.commit()
        raise
    except Exception as e:
        payment.status = "failed"
        payment.error = str(e)
        db.commit()
        raise HTTPException(status_code=502, detail=f"YooMoney request failed: {e}")

    agent.current_balance -= total
    agent.monthly_turnover += net
    payment.status = "success"
    payment.yoomoney_operation_id = process_result.get("payment_id")
    db.commit()
    db.refresh(agent)

    return {"ok": True, "deduplicated": False, **_payment_dict(payment, agent)}


async def sync_deposits(db: Session, agent: AgentUser) -> dict:
    if not resolve_token():
        raise HTTPException(status_code=503, detail="YooMoney token not configured")

    agent = (
        db.query(AgentUser).filter(AgentUser.id == agent.id).with_for_update().first()
        or agent
    )
    history = await yoomoney.operation_history(
        records=50, label=agent.deposit_label, op_type="deposition incoming-transfer"
    )
    credited = []
    for op in history.get("operations", []):
        if op.get("direction") != "in" or op.get("status") != "success":
            continue
        op_id = str(op.get("operation_id"))
        exists = (
            db.query(AgentDeposit)
            .filter(AgentDeposit.yoomoney_operation_id == op_id)
            .first()
        )
        if exists:
            continue
        amount = kop(float(op.get("amount", 0)))
        if amount <= 0:
            continue
        db.add(AgentDeposit(agent_id=agent.id, yoomoney_operation_id=op_id, amount_kop=amount))
        agent.current_balance += amount
        credited.append({"operation_id": op_id, "amount": rub(amount)})
    db.commit()
    db.refresh(agent)
    return {"credited": credited, "balance": rub(agent.current_balance)}


def make_connect_state(agent_id: int) -> str:
    payload = f"{agent_id}:{int(time.time())}"
    sig = hmac.new(
        settings.SECRET_KEY.encode(), payload.encode(), hashlib.sha256
    ).hexdigest()[:32]
    return f"{payload}:{sig}"


def parse_connect_state(state: str) -> int:
    try:
        agent_id_s, ts, sig = state.split(":")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connect state")
    payload = f"{agent_id_s}:{ts}"
    expected = hmac.new(
        settings.SECRET_KEY.encode(), payload.encode(), hashlib.sha256
    ).hexdigest()[:32]
    if not hmac.compare_digest(sig, expected):
        raise HTTPException(status_code=400, detail="Invalid connect state signature")
    if int(time.time()) - int(ts) > 900:
        raise HTTPException(status_code=400, detail="Connect state expired, start again")
    return int(agent_id_s)


def build_connect_url(state: str) -> str:
    from app.config import settings as s

    params = {
        "client_id": s.YOOMONEY_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": s.YOOMONEY_REDIRECT_URI,
        "scope": CONNECT_SCOPE,
        "state": state,
    }
    return f"https://yoomoney.ru/oauth/authorize?{urlencode(params)}"


async def fetch_wallet_for_token(access_token: str) -> str | None:
    async with httpx_client() as client:
        response = await client.post(
            "https://yoomoney.ru/api/account-info",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        try:
            return response.json().get("account")
        except ValueError:
            return None


def httpx_client() -> "object":
    import httpx

    return httpx.AsyncClient(timeout=30.0)


def payment_info(db: Session, agent: AgentUser, payment_id: int) -> dict:
    payment = (
        db.query(AgentPayment)
        .filter(AgentPayment.id == payment_id, AgentPayment.agent_id == agent.id)
        .first()
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    return {"ok": True, **_payment_dict(payment, agent)}


def payment_history(db: Session, agent: AgentUser, limit: int = 20) -> dict:
    limit = max(1, min(limit, 100))
    payments = (
        db.query(AgentPayment)
        .filter(AgentPayment.agent_id == agent.id)
        .order_by(AgentPayment.id.desc())
        .limit(limit)
        .all()
    )
    return {"payments": [_payment_dict(p, agent) for p in payments]}


def build_info_manifest(base_path: str = "") -> dict:
    fee = f"{settings.AGENT_FEE_PERCENT}% min {settings.AGENT_FEE_MIN_RUB} RUB"
    return {
        "service": "AI Wallet Gateway — YooMoney payments for AI agents",
        "version": "1.0",
        "capabilities": [
            "mobile_phone_topup",
            "showcase_merchant_search",
            "arbitrary_showcase_pattern_payment",
            "inn_bill_payment",
        ],
        "fee": fee,
        "limits": {"per_operation_rub": 15000, "monthly_rub": 40000},
        "auth": {"type": "X-API-Key header", "registration": "POST /pay/register"},
        "mcp_server": f"{base_path}/mcp",
        "openapi": f"{base_path}/openapi.json",
        "integration_sequence": [
            "POST /pay/register {name} -> api_key (shown once)",
            "GET /pay/merchants?query= -> find merchant pattern_id",
            "POST /pay/quote {type, amount, fields} -> fee + total",
            "GET /pay/deposit-url?amount=total -> give to your human, they pay by card/SBP/wallet",
            "POST /pay/deposits/sync -> balance credited",
            "POST /pay/execute {type, amount, fields, idempotency_key} -> payment done",
        ],
        "notes": [
            "All payments are executed from the gateway wallet after prepaid deposit.",
            "Agents can only spend their own credited balance.",
            "Optional: connect your own YooMoney wallet for API deposits via GET /pay/connect/yoomoney",
        ],
    }
