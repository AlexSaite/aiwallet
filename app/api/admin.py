import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.payments import get_current_user
from app.config import settings
from app.database import get_db
from app.models.agent import AgentDeposit, AgentPayment, AgentUser
from app.models.user import User
from app.services import agent_pay

router = APIRouter(prefix="/admin", tags=["gateway-admin"])


def require_admin(user: User = Depends(get_current_user)) -> User:
    allowed = settings.admin_user_ids()
    if not allowed:
        raise HTTPException(
            status_code=503,
            detail="Admin endpoints disabled: set ADMIN_USER_IDS (comma-separated user ids) in .env",
        )
    if user.id not in allowed:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


@router.get("/agents")
def agents(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(AgentUser).order_by(AgentUser.id.desc()).all()
    return {
        "agents": [
            {
                "agent_id": a.id,
                "name": a.name,
                "api_key_prefix": a.api_key_prefix,
                "balance": agent_pay.rub(a.current_balance),
                "monthly_turnover": agent_pay.rub(a.monthly_turnover),
                "is_active": a.is_active,
                "wallet_number": a.wallet_number,
            }
            for a in rows
        ]
    }


class ConfirmDepositRequest(BaseModel):
    agent_id: int
    amount_rub: float
    note: str = ""


@router.post("/deposits/confirm")
def confirm_deposit(
    body: ConfirmDepositRequest,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    amount = agent_pay.kop(body.amount_rub)
    if amount <= 0:
        raise HTTPException(status_code=400, detail="amount_rub must be positive")
    agent = (
        db.query(AgentUser).filter(AgentUser.id == body.agent_id).with_for_update().first()
    )
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    op_id = f"manual:{uuid.uuid4().hex[:12]}"
    db.add(
        AgentDeposit(
            agent_id=agent.id, yoomoney_operation_id=op_id, amount_kop=amount, source="manual"
        )
    )
    agent.current_balance += amount
    db.commit()
    db.refresh(agent)
    return {
        "ok": True,
        "agent_id": agent.id,
        "credited": agent_pay.rub(amount),
        "balance": agent_pay.rub(agent.current_balance),
        "reference": op_id,
    }


@router.get("/payments")
def payments(limit: int = 50, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    limit = max(1, min(limit, 200))
    rows = (
        db.query(AgentPayment)
        .order_by(AgentPayment.id.desc())
        .limit(limit)
        .all()
    )
    agents = {a.id: a.name for a in db.query(AgentUser).all()}
    return {
        "payments": [
            {
                "payment_id": p.id,
                "agent": agents.get(p.agent_id, str(p.agent_id)),
                "kind": p.kind,
                "merchant_ref": p.merchant_ref,
                "amount": agent_pay.rub(p.amount_net_kop),
                "fee": agent_pay.rub(p.fee_kop),
                "total": agent_pay.rub(p.amount_total_kop),
                "status": p.status,
                "yoomoney_operation_id": p.yoomoney_operation_id,
                "error": p.error,
            }
            for p in rows
        ]
    }
