import math

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import jwt
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.user import KOPECKS_PER_RUB, User
from app.services.yoomoney import YooMoneyClient
from app.services.yoomoney_auth import resolve_token
from app.services import yoomoney_showcase

router = APIRouter(prefix="/payments", tags=["payments"])
yoomoney = YooMoneyClient()
security = HTTPBearer()


class PaymentRequest(BaseModel):
    to: str
    amount: float
    comment: str = ""

    @field_validator("amount")
    @classmethod
    def amount_finite_positive(cls, v: float) -> float:
        if not math.isfinite(v) or v <= 0:
            raise ValueError("amount must be a finite positive number")
        return v


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        user_id = int(payload["sub"])
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")


def _require_yoomoney_token():
    if not resolve_token():
        raise HTTPException(
            status_code=503,
            detail=(
                "YooMoney token not configured: authorize the app via GET /yoomoney/auth "
                "or set YOOMONEY_TOKEN in .env"
            ),
        )


def _yoomoney_failure_detail(result: dict, fallback: str) -> str:
    detail = result.get("error") or fallback
    if result.get("ext_action_description"):
        detail += f" ({result['ext_action_description']})"
    if result.get("ext_action_uri"):
        detail += f" — resolve at {result['ext_action_uri']}"
    if result.get("error_description"):
        detail += f" [{result['error_description']}]"
    return detail


def _check_payment_limits(user: User, amount_rub: float) -> int:
    amount_kop = round(amount_rub * KOPECKS_PER_RUB)
    if amount_kop <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")

    if amount_kop > user.balance_limit:
        raise HTTPException(
            status_code=400,
            detail=f"Per-operation limit exceeded ({user.balance_limit / KOPECKS_PER_RUB} RUB)",
        )

    if user.monthly_turnover + amount_kop > user.monthly_limit:
        raise HTTPException(
            status_code=400,
            detail=f"Monthly limit exceeded ({user.monthly_limit / KOPECKS_PER_RUB} RUB)",
        )
    return amount_kop


async def _request_and_process(user: User, params: dict, amount_kop: int, amount_rub: float) -> dict:
    try:
        request_result = await yoomoney.request_payment_params(params)
        if request_result.get("status") != "success":
            raise HTTPException(
                status_code=400,
                detail=_yoomoney_failure_detail(request_result, "Payment request failed"),
            )

        request_id = request_result["request_id"]

        process_result = await yoomoney.process_payment(request_id)
        if process_result.get("status") != "success":
            raise HTTPException(
                status_code=400,
                detail=_yoomoney_failure_detail(process_result, "Payment confirmation failed"),
            )
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"YooMoney request failed: {e}")

    return {
        "success": True,
        "payment_id": process_result.get("payment_id"),
        "amount": amount_rub,
        "contract": request_result.get("contract"),
        "balance": process_result.get("balance"),
    }


async def execute_payment(
    db: Session, user: User, to: str, amount_rub: float, comment: str = ""
) -> dict:
    locked = db.query(User).filter(User.id == user.id).with_for_update().first() or user
    amount_kop = _check_payment_limits(locked, amount_rub)
    _require_yoomoney_token()
    result = await _request_and_process(
        locked,
        {
            "pattern_id": "p2p",
            "to": to,
            "amount": str(amount_rub),
            "comment": comment,
        },
        amount_kop,
        amount_rub,
    )
    locked.monthly_turnover += amount_kop
    db.commit()
    return result


async def execute_showcase_payment(
    db: Session, user: User, payment_params: dict, amount_rub: float
) -> dict:
    locked = db.query(User).filter(User.id == user.id).with_for_update().first() or user
    amount_kop = _check_payment_limits(locked, amount_rub)
    _require_yoomoney_token()
    result = await _request_and_process(locked, payment_params, amount_kop, amount_rub)
    locked.monthly_turnover += amount_kop
    db.commit()
    return result


@router.get("/balance")
async def get_balance(user: User = Depends(get_current_user)):
    _require_yoomoney_token()
    try:
        info = await yoomoney.account_info()
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"YooMoney request failed: {e}")

    return {
        "balance": info.get("balance"),
        "currency": info.get("currency"),
        "account": info.get("account"),
        "limit": user.balance_limit / KOPECKS_PER_RUB,
    }


@router.get("/history")
async def get_history(
    records: int = 10,
    user: User = Depends(get_current_user),
):
    records = max(1, min(records, 100))
    _require_yoomoney_token()
    try:
        history = await yoomoney.operation_history(records)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"YooMoney request failed: {e}")

    return {"operations": history.get("operations", [])}


@router.post("/make")
async def make_payment(
    request: PaymentRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await execute_payment(
        db=db,
        user=user,
        to=request.to,
        amount_rub=request.amount,
        comment=request.comment,
    )


class MobileTopupRequest(BaseModel):
    phone: str
    amount: float
    operator: str = ""

    @field_validator("amount")
    @classmethod
    def amount_finite_positive(cls, v: float) -> float:
        if not math.isfinite(v) or v <= 0:
            raise ValueError("amount must be a finite positive number")
        return v


@router.get("/showcase/search")
async def showcase_search(
    query: str,
    records: int = 5,
    user: User = Depends(get_current_user),
):
    try:
        results = yoomoney_showcase.find_operator_pattern(query, records)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Showcase search failed: {e}")
    return {"results": results}


@router.get("/showcase/form/{pattern_id}")
async def showcase_form(
    pattern_id: str,
    user: User = Depends(get_current_user),
):
    try:
        form = yoomoney_showcase.get_form(pattern_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Showcase request failed: {e}")
    return form


@router.post("/topup/mobile")
async def topup_mobile(
    request: MobileTopupRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        prepared = yoomoney_showcase.prepare_topup_payment(
            request.phone, request.amount, request.operator or None
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Showcase request failed: {e}")

    return await execute_showcase_payment(db, user, prepared["payment_params"], request.amount)
