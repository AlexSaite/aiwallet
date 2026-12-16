import httpx

from app.config import settings
from app.database import SessionLocal
from app.models.app_setting import AppSetting

OAUTH_BASE_URL = "https://yoomoney.ru"
TOKEN_SETTING_KEY = "yoomoney_access_token"


def resolve_token() -> str | None:
    if settings.YOOMONEY_TOKEN:
        return settings.YOOMONEY_TOKEN
    db = SessionLocal()
    try:
        row = db.query(AppSetting).filter(AppSetting.key == TOKEN_SETTING_KEY).first()
        return row.value if row else None
    finally:
        db.close()


def store_token(db, token: str) -> None:
    row = db.query(AppSetting).filter(AppSetting.key == TOKEN_SETTING_KEY).first()
    if row:
        row.value = token
    else:
        db.add(AppSetting(key=TOKEN_SETTING_KEY, value=token))
    db.commit()


class YooMoneyAuthService:
    def is_client_configured(self) -> bool:
        return bool(settings.YOOMONEY_CLIENT_ID and settings.YOOMONEY_REDIRECT_URI)

    def get_authorize_form(self) -> str:
        from html import escape

        return (
            "<html><body onload='document.forms[0].submit()'>"
            "<p>Redirecting to YooMoney authorization...</p>"
            f"<form method='post' action='{OAUTH_BASE_URL}/oauth/authorize'>"
            f"<input type='hidden' name='client_id' value='{escape(settings.YOOMONEY_CLIENT_ID)}'>"
            "<input type='hidden' name='response_type' value='code'>"
            f"<input type='hidden' name='redirect_uri' value='{escape(settings.YOOMONEY_REDIRECT_URI)}'>"
            f"<input type='hidden' name='scope' value='{escape(settings.YOOMONEY_SCOPE)}'>"
            "<noscript><button type='submit'>Continue</button></noscript>"
            "</form></body></html>"
        )

    async def exchange_code(self, code: str) -> dict:
        data = {
            "code": code,
            "client_id": settings.YOOMONEY_CLIENT_ID,
            "grant_type": "authorization_code",
            "redirect_uri": settings.YOOMONEY_REDIRECT_URI,
        }
        if settings.YOOMONEY_CLIENT_SECRET:
            data["client_secret"] = settings.YOOMONEY_CLIENT_SECRET

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{OAUTH_BASE_URL}/oauth/token",
                data=data,
            )
            try:
                return response.json()
            except ValueError:
                response.raise_for_status()
                return {}
