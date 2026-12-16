import re

import httpx

BASE_URL = "https://yoomoney.ru"
SEARCH_URL = f"{BASE_URL}/api/showcase-search"

OPERATOR_PATTERNS = {
    "megafon": 337,
    "mts": 335,
    "beeline": 343,
}

PHONE_RE = re.compile(r"^\+?7\d{10}$|^\+?8\d{10}$")


def normalize_phone(phone: str) -> dict | None:
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    if len(digits) != 11 or not digits.startswith("7"):
        return None
    return {"e164": digits, "local10": digits[1:]}


def find_operator_pattern(query: str, records: int = 5) -> list[dict]:
    response = httpx.get(
        SEARCH_URL,
        params={"query": query, "records": str(records)},
        headers={"Accept-Language": "ru"},
        timeout=30.0,
    )
    response.raise_for_status()
    return response.json().get("result", [])


def get_form(pattern_id: int | str) -> dict:
    with httpx.Client(timeout=30.0) as client:
        url = f"{BASE_URL}/api/showcase/{pattern_id}"
        for _ in range(3):
            response = client.get(url, headers={"Accept-Language": "ru"})
            if response.status_code == 301:
                url = response.headers["location"]
                continue
            break
        if response.status_code == 404:
            raise ValueError(f"Showcase form {pattern_id} not found")
        if response.status_code not in (200, 300):
            response.raise_for_status()
        submit_url = response.headers.get("location") or str(response.url)
        body = response.json()
        return {
            "pattern_id": pattern_id,
            "title": body.get("title"),
            "money_source": body.get("money_source", []),
            "hidden_fields": body.get("hidden_fields", {}),
            "form": body.get("form", []),
            "submit_url": submit_url,
        }


def submit_form(url: str, data: dict) -> dict:
    with httpx.Client(timeout=30.0) as client:
        response = client.post(
            url,
            data=data,
            headers={"Accept-Language": "ru"},
        )
        if response.status_code == 404:
            raise ValueError(f"Showcase step not found: {url}")
        body = response.json()
        if response.status_code == 200:
            return {"kind": "payment_params", "params": body.get("params", {})}
        if response.status_code == 300:
            return {
                "kind": "next_step",
                "submit_url": response.headers["location"],
                "form": body.get("form", []),
                "hidden_fields": body.get("hidden_fields", {}),
            }
        if response.status_code == 400:
            return {"kind": "errors", "errors": body.get("error", []), "form": body.get("form", [])}
        response.raise_for_status()
        return {"kind": "errors", "errors": [{"alert": f"Unexpected status {response.status_code}"}], "form": []}


def _walk_controls(items: list):
    for item in items:
        t = item.get("type")
        if t == "group":
            yield from _walk_controls(item.get("items", []))
        elif t in ("submit", "p"):
            continue
        else:
            yield item


def fill_form_values(form: list, phone_variants: dict | None, amount: float) -> tuple[dict, list[str]]:
    values: dict = {}
    phone_fields: list[str] = []
    filled_amount = False
    for control in _walk_controls(form):
        name = control.get("name")
        ctype = control.get("type")
        if not name or control.get("readonly"):
            continue
        if ctype == "amount" and not filled_amount:
            values[name] = str(amount)
            filled_amount = True
        elif phone_variants and (ctype == "tel" or "phone" in name.lower()):
            values[name] = phone_variants["e164"] if ctype == "tel" else phone_variants["local10"]
            phone_fields.append(name)
    return values, phone_fields


def _swap_phone_format(payload: dict, phone_fields: list[str], phone_variants: dict) -> dict:
    swapped = dict(payload)
    for name in phone_fields:
        current = swapped.get(name)
        if current == phone_variants["e164"]:
            swapped[name] = phone_variants["local10"]
        else:
            swapped[name] = phone_variants["e164"]
    return swapped


def prepare_pattern_payment(pattern_id: int | str, amount: float, fields: dict | None = None) -> dict:
    form_data = get_form(pattern_id)
    values, _ = fill_form_values(form_data["form"], None, amount)
    amount_names = {
        c.get("name") for c in _walk_controls(form_data["form"]) if c.get("type") == "amount"
    }
    for key, value in (fields or {}).items():
        if key in amount_names:
            continue
        values[key] = value

    payload = {**values, **form_data["hidden_fields"]}
    step = form_data
    for _ in range(5):
        result = submit_form(step["submit_url"], payload)
        if result["kind"] == "payment_params":
            return {
                "pattern_id": pattern_id,
                "title": form_data.get("title"),
                "payment_params": result["params"],
            }
        if result["kind"] == "next_step":
            step = result
            payload = {**payload, **result.get("hidden_fields", {})}
            continue
        raise ValueError(f"Showcase validation failed: {result['errors']}")

    raise ValueError("Too many showcase form steps")


def prepare_topup_payment(phone: str, amount: float, operator: str | None = None) -> dict:
    phone_variants = normalize_phone(phone)
    if not phone_variants:
        raise ValueError(f"Invalid phone number: {phone}")

    if operator and operator.lower() in OPERATOR_PATTERNS:
        pattern_id = OPERATOR_PATTERNS[operator.lower()]
    elif operator:
        matches = find_operator_pattern(operator, records=1)
        if not matches:
            raise ValueError(f"No showcase form found for operator: {operator}")
        pattern_id = matches[0]["id"]
    else:
        matches = find_operator_pattern(phone_variants["e164"], records=5)
        if matches:
            pattern_id = matches[0]["id"]
        else:
            raise ValueError("Could not resolve operator for phone; specify operator explicitly")

    form_data = get_form(pattern_id)
    values, phone_fields = fill_form_values(form_data["form"], phone_variants, amount)

    step = form_data
    payload = {**values, **step["hidden_fields"]}
    max_steps = 5
    retried_phone = False
    for _ in range(max_steps):
        result = submit_form(step["submit_url"], payload)
        if result["kind"] == "payment_params":
            return {"pattern_id": pattern_id, "payment_params": result["params"]}
        if result["kind"] == "next_step":
            step = result
            payload = {**payload, **result.get("hidden_fields", {})}
            continue
        error_names = {e.get("name") for e in result["errors"]}
        if not retried_phone and error_names & set(phone_fields):
            payload = _swap_phone_format(payload, phone_fields, phone_variants)
            retried_phone = True
            continue
        raise ValueError(f"Showcase validation failed: {result['errors']}")

    raise ValueError("Too many showcase form steps")
