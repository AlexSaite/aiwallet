import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])

auth_service = AuthService()


def _credentials_configured() -> bool:
    return bool(settings.TINKOFF_CLIENT_ID and settings.TINKOFF_CLIENT_SECRET)


@router.get("/login")
def login():
    if not _credentials_configured():
        raise HTTPException(
            status_code=503,
            detail="Tinkoff ID credentials not configured: set TINKOFF_CLIENT_ID and TINKOFF_CLIENT_SECRET in .env",
        )
    return RedirectResponse(auth_service.get_auth_url())


@router.get("/callback")
async def callback(code: str, db: Session = Depends(get_db)):
    if not _credentials_configured():
        raise HTTPException(
            status_code=503,
            detail="Tinkoff ID credentials not configured: set TINKOFF_CLIENT_ID and TINKOFF_CLIENT_SECRET in .env",
        )
    try:
        token_data = await auth_service.exchange_code_for_token(code)
        if "error" in token_data:
            raise HTTPException(
                status_code=400,
                detail=token_data.get("error_description") or token_data["error"],
            )
        access_token = token_data.get("access_token")
        if not access_token:
            raise HTTPException(status_code=400, detail="No access_token in Tinkoff ID response")

        user_info = await auth_service.get_user_info(access_token)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Tinkoff ID request failed: {e}")

    tinkoff_id = user_info.get("sub")
    if not tinkoff_id:
        raise HTTPException(status_code=400, detail="No 'sub' in Tinkoff ID userinfo")

    user = db.query(User).filter(User.tinkoff_id == tinkoff_id).first()
    if not user:
        user = User(
            tinkoff_id=tinkoff_id,
            name=user_info.get("name"),
            phone=user_info.get("phone"),
            kyc_level="anonymous",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    jwt_token = auth_service.create_jwt_token(user.id)

    return {
        "access_token": jwt_token,
        "user_id": user.id,
        "name": user.name,
        "kyc_level": user.kyc_level,
    }
