import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.yoomoney_auth import YooMoneyAuthService, resolve_token, store_token

router = APIRouter(prefix="/yoomoney", tags=["yoomoney-auth"])

yoomoney_auth = YooMoneyAuthService()


def _require_client_configured():
    if not yoomoney_auth.is_client_configured():
        raise HTTPException(
            status_code=503,
            detail=(
                "YooMoney app not registered: set YOOMONEY_CLIENT_ID and "
                "YOOMONEY_REDIRECT_URI in .env (register the app at "
                "https://yoomoney.ru/myservices/new)"
            ),
        )


@router.get("/auth")
def auth():
    _require_client_configured()
    return HTMLResponse(yoomoney_auth.get_authorize_form())


@router.get("/callback")
async def callback(code: str = None, error: str = None, error_description: str = None, db: Session = Depends(get_db)):
    _require_client_configured()
    if error:
        raise HTTPException(
            status_code=400,
            detail=f"YooMoney authorization declined: {error} {error_description or ''}".strip(),
        )
    if not code:
        raise HTTPException(status_code=400, detail="No authorization code in callback")

    try:
        token_data = await yoomoney_auth.exchange_code(code)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"YooMoney token request failed: {e}")

    access_token = token_data.get("access_token")
    if not access_token:
        raise HTTPException(
            status_code=400,
            detail=f"Token exchange failed: {token_data.get('error', 'unknown error')}",
        )

    store_token(db, access_token)

    return {
        "success": True,
        "message": "YooMoney access token obtained and stored. Note: repeating the authorization annuls the previously granted permissions of this app.",
        "access_token": access_token,
    }


@router.get("/status")
def status():
    token = resolve_token()
    return {
        "client_configured": yoomoney_auth.is_client_configured(),
        "token_configured": bool(token),
        "token_preview": (token[:10] + "..." + token[-6:]) if token else None,
    }
