from django.core.paginator import Paginator

PER_PAGE = 20


def page_number(request):
    raw = request.GET.get("page")
    try:
        number = int(raw)
    except (TypeError, ValueError):
        return 1
    return max(1, number)


def query_without_page(request):
    params = request.GET.copy()
    params.pop("page", None)
    encoded = params.urlencode()
    return encoded


def normalize_phone_digits(raw):
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    elif len(digits) == 10:
        digits = "7" + digits
    return digits


def normalize_phone_e164(raw):
    digits = normalize_phone_digits(raw)
    if len(digits) == 11 and digits.startswith("7"):
        return "+" + digits
    return None


def find_client_by_login(login):
    from catalog.db import SCHEMA_QUOTED, fetch_one

    value = str(login).strip()
    if not value:
        return None
    digits = normalize_phone_digits(value)
    if digits and len(digits) < 10:
        digits = ""
    return fetch_one(
        f"SELECT client_id, full_name FROM {SCHEMA_QUOTED}.client "
        "WHERE lower(COALESCE(email, '')) = lower(%s) "
        "OR (%s <> '' AND regexp_replace(COALESCE(phone, ''), '[^0-9]', '', 'g') = %s) "
        "ORDER BY client_id LIMIT 1",
        [value, digits, digits],
    )
