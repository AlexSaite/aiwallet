from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from jose import jwt

from app.config import settings

AUTH_BASE_URL = "https://id.tinkoff.ru"


class AuthService:
    def get_auth_url(self) -> str:
        params = {
            "client_id": settings.TINKOFF_CLIENT_ID,
            "redirect_uri": settings.TINKOFF_REDIRECT_URI,
            "response_type": "code",
            "scope": "openid profile",
        }
        return f"{AUTH_BASE_URL}/auth/authorize?{urlencode(params)}"

    async def exchange_code_for_token(self, code: str) -> dict:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{AUTH_BASE_URL}/auth/token",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "client_id": settings.TINKOFF_CLIENT_ID,
                    "client_secret": settings.TINKOFF_CLIENT_SECRET,
                    "redirect_uri": settings.TINKOFF_REDIRECT_URI,
                },
            )
            try:
                return response.json()
            except ValueError:
                response.raise_for_status()
                return {}

    async def get_user_info(self, access_token: str) -> dict:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{AUTH_BASE_URL}/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            try:
                return response.json()
            except ValueError:
                response.raise_for_status()
                return {}

    def create_jwt_token(self, user_id: int) -> str:
        payload = {
            "sub": str(user_id),
            "exp": datetime.now(timezone.utc) + timedelta(hours=24),
        }
        return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
