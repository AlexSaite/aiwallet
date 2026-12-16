import httpx

from app.config import settings
from app.services.yoomoney_auth import resolve_token

BASE_URL = "https://yoomoney.ru/api"


class YooMoneyClient:
    def __init__(self):
        self.base_url = BASE_URL

    def _headers(self) -> dict:
        token = resolve_token()
        if not token:
            return {}
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/x-www-form-urlencoded",
        }

    async def account_info(self) -> dict:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.base_url}/account-info",
                headers=self._headers(),
            )
            return response.json()

    async def operation_history(self, records: int = 30, label: str | None = None, op_type: str | None = None) -> dict:
        data = {"records": str(records)}
        if label:
            data["label"] = label
        if op_type:
            data["type"] = op_type
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.base_url}/operation-history",
                headers=self._headers(),
                data=data,
            )
            return response.json()

    async def request_payment(self, to: str, amount: float, comment: str = "") -> dict:
        data = {
            "pattern_id": "p2p",
            "to": to,
            "amount": str(amount),
            "comment": comment,
        }
        return await self.request_payment_params(data)

    async def request_payment_params(self, params: dict) -> dict:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.base_url}/request-payment",
                headers=self._headers(),
                data={k: str(v) for k, v in params.items()},
            )
            try:
                return response.json()
            except ValueError:
                return {
                    "status": "refused",
                    "error": f"http_{response.status_code}",
                    "error_description": response.text[:200],
                }

    async def process_payment(self, request_id: str) -> dict:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.base_url}/process-payment",
                headers=self._headers(),
                data={"request_id": request_id},
            )
            return response.json()
