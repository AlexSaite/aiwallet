import json

from app.models.user import KOPECKS_PER_RUB, User
from app.services.ollama import OllamaClient
from app.services.yoomoney import YooMoneyClient
from app.services.yoomoney_auth import resolve_token

SYSTEM_PROMPT = """Ты — AI ассистент управления кошельком. Отвечай ТОЛЬКО валидным JSON без пояснений и markdown, строго в формате:
{"action": "...", "params": {...}, "response": "..."}
Доступные action: "check_balance" (без params), "make_payment" (params: {"to": "номер кошелька YooMoney", "amount": число в рублях, "comment": "..."}), "topup_phone" (params: {"phone": "номер телефона", "amount": число в рублях, "operator": "megafon|mts|beeline" — необязательно}), "none" (если команду выполнить нельзя).
make_payment — перевод денег на другой кошелёк YooMoney. topup_phone — пополнение баланса мобильного телефона.
Если команда не про баланс кошелька, не про перевод на кошелёк и не про пополнение телефона — всегда action: "none".
Если в команде нет суммы — НЕ придумывай сумму: верни action: "none" и в response попроси пользователя указать сумму.
Пример: {"action": "make_payment", "params": {"to": "41001234567890", "amount": 100, "comment": ""}, "response": "Выполняю перевод 100 руб"}"""


def extract_json(text: str) -> dict | None:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None


class PaymentAgent:
    def __init__(self):
        self.ollama = OllamaClient()
        self.yoomoney = YooMoneyClient()

    async def process_command(self, command: str, user: User, db) -> dict:
        balance_rub = user.current_balance / KOPECKS_PER_RUB
        prompt = (
            f"Команда пользователя: {command}\n"
            f"Текущий баланс: {balance_rub} руб\n"
            "Какое действие выполнить? Ответь только JSON."
        )

        llm_response = await self.ollama.generate(prompt, SYSTEM_PROMPT)

        parsed = extract_json(llm_response)
        if not parsed or "action" not in parsed:
            return {"action": "none", "params": {}, "response": llm_response}

        action = parsed.get("action")
        params = parsed.get("params") or {}
        response_text = parsed.get("response", "")

        if action == "check_balance":
            if not resolve_token():
                return {
                    "action": "none",
                    "params": {},
                    "response": "YooMoney token not configured — cannot check live balance",
                }
            info = await self.yoomoney.account_info()
            return {
                "action": action,
                "params": {},
                "response": f"Ваш баланс: {info.get('balance')} руб",
            }

        if action == "make_payment":
            from app.api.payments import execute_payment

            to = params.get("to")
            amount = params.get("amount")
            if not to or amount is None:
                return {
                    "action": "none",
                    "params": params,
                    "response": "Недостаточно параметров для перевода: нужны 'to' и 'amount'",
                }
            payment = await execute_payment(
                db=db,
                user=user,
                to=str(to),
                amount_rub=float(amount),
                comment=str(params.get("comment", "")),
            )
            return {
                "action": action,
                "params": params,
                "response": response_text or f"Перевод {amount} руб выполнен",
                "payment": payment,
            }

        if action == "topup_phone":
            from app.api.payments import execute_showcase_payment
            from app.services.yoomoney_showcase import prepare_topup_payment

            phone = params.get("phone")
            amount = params.get("amount")
            if not phone or amount is None:
                return {
                    "action": "none",
                    "params": params,
                    "response": "Недостаточно параметров для пополнения телефона: нужны 'phone' и 'amount'",
                }
            try:
                prepared = prepare_topup_payment(
                    str(phone), float(amount), params.get("operator") or None
                )
            except ValueError as e:
                return {"action": "none", "params": params, "response": str(e)}
            payment = await execute_showcase_payment(
                db=db, user=user, payment_params=prepared["payment_params"], amount_rub=float(amount)
            )
            return {
                "action": action,
                "params": params,
                "response": response_text or f"Мобильный платёж на {amount} руб выполнен",
                "payment": payment,
            }

        return {"action": "none", "params": params, "response": response_text or llm_response}
