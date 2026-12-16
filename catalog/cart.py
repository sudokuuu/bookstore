import json
from decimal import Decimal, ROUND_HALF_UP

from django.core import signing

from catalog.auth import get_buyer_id
from catalog.db import SCHEMA_QUOTED, fetch_all, fetch_one

CART_COOKIE = "cart"
CART_SALT = "bookstore.cart"
CART_MAX_AGE = 30 * 24 * 60 * 60
MAX_QTY = 99


def get_cart_items(request):
    try:
        raw = request.get_signed_cookie(
            CART_COOKIE, default=None, salt=CART_SALT, max_age=CART_MAX_AGE
        )
    except signing.BadSignature:
        return []
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    collected = {}
    for entry in data:
        if not isinstance(entry, dict):
            continue
        try:
            book_id = int(entry.get("book_id"))
            quantity = int(entry.get("quantity", 0))
        except (TypeError, ValueError):
            continue
        if book_id > 0 and quantity > 0:
            collected[book_id] = min(MAX_QTY, collected.get(book_id, 0) + quantity)
    return [{"book_id": book_id, "quantity": quantity} for book_id, quantity in collected.items()]


def save_cart(response, items):
    cleaned = []
    for entry in items:
        try:
            book_id = int(entry["book_id"])
            quantity = int(entry["quantity"])
        except (KeyError, TypeError, ValueError):
            continue
        if book_id > 0 and quantity > 0:
            cleaned.append({"book_id": book_id, "quantity": min(MAX_QTY, quantity)})
    if cleaned:
        response.set_signed_cookie(
            CART_COOKIE,
            json.dumps(cleaned),
            salt=CART_SALT,
            max_age=CART_MAX_AGE,
            httponly=True,
            samesite="Lax",
        )
    else:
        response.delete_cookie(CART_COOKIE)
    return response


def cart_quantity(request):
    return sum(item["quantity"] for item in get_cart_items(request))


def _money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calc_prices(base_price, promo_percent, personal_percent):
    base = _money(base_price)
    promo = Decimal(str(promo_percent or 0))
    personal = Decimal(str(personal_percent or 0))
    after_promo = (base * (Decimal("100") - promo) / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    final = (after_promo * (Decimal("100") - personal) / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    if final < Decimal("0.01"):
        final = Decimal("0.01")
    return base, after_promo, final


def active_promo_map(book_ids):
    if not book_ids:
        return {}
    placeholders = ", ".join(["%s"] * len(book_ids))
    rows = fetch_all(
        f"SELECT bp.book_id, MAX(p.discount_percent) AS discount_percent "
        f"FROM {SCHEMA_QUOTED}.book_promotion bp "
        f"JOIN {SCHEMA_QUOTED}.promotion p ON p.promotion_id = bp.promotion_id "
        f"WHERE bp.book_id IN ({placeholders}) AND p.discount_percent IS NOT NULL "
        "AND (p.start_date IS NULL OR p.start_date::date <= CURRENT_DATE) "
        "AND (p.end_date IS NULL OR p.end_date::date >= CURRENT_DATE) "
        "GROUP BY bp.book_id",
        list(book_ids),
    )
    return {row["book_id"]: int(row["discount_percent"] or 0) for row in rows}


def build_cart(request):
    raw_items = get_cart_items(request)
    buyer_id = get_buyer_id(request)
    buyer = None
    personal_percent = 0
    if buyer_id:
        buyer = fetch_one(
            f"SELECT client_id, full_name, email, phone, personal_discount_percent "
            f"FROM {SCHEMA_QUOTED}.client WHERE client_id = %s",
            [buyer_id],
        )
        if buyer:
            personal_percent = int(buyer["personal_discount_percent"] or 0)

    zero = Decimal("0.00")
    result = {
        "items": [],
        "total_base": zero,
        "total_promo_saving": zero,
        "total_personal_saving": zero,
        "total_saving": zero,
        "total_payable": zero,
        "personal_percent": personal_percent,
        "buyer": buyer,
    }
    if not raw_items:
        return result

    book_ids = [item["book_id"] for item in raw_items]
    placeholders = ", ".join(["%s"] * len(book_ids))
    books = fetch_all(
        f"SELECT book_id, title, price, stock_quantity FROM {SCHEMA_QUOTED}.book "
        f"WHERE book_id IN ({placeholders})",
        book_ids,
    )
    book_map = {row["book_id"]: row for row in books}
    promo_map = active_promo_map(book_ids)

    items = []
    total_base = zero
    total_promo_saving = zero
    total_personal_saving = zero
    for entry in raw_items:
        book = book_map.get(entry["book_id"])
        if not book:
            continue
        quantity = entry["quantity"]
        base_price, after_promo, final_price = calc_prices(
            book["price"], promo_map.get(book["book_id"], 0), personal_percent
        )
        line_base = base_price * quantity
        line_promo_saving = (base_price - after_promo) * quantity
        line_personal_saving = (after_promo - final_price) * quantity
        line_final = final_price * quantity
        stock_available = int(book["stock_quantity"] or 0)
        items.append(
            {
                "book_id": book["book_id"],
                "title": book["title"],
                "quantity": quantity,
                "base_price": base_price,
                "after_promo_price": after_promo,
                "final_price": final_price,
                "promo_percent": promo_map.get(book["book_id"], 0),
                "personal_percent": personal_percent,
                "line_base": line_base,
                "line_promo_saving": line_promo_saving,
                "line_personal_saving": line_personal_saving,
                "line_saving": line_base - line_final,
                "line_final": line_final,
                "discounted": final_price < base_price,
                "stock_available": stock_available,
                "in_stock": quantity <= stock_available,
            }
        )
        total_base += line_base
        total_promo_saving += line_promo_saving
        total_personal_saving += line_personal_saving

    result.update(
        {
            "items": items,
            "total_base": total_base,
            "total_promo_saving": total_promo_saving,
            "total_personal_saving": total_personal_saving,
            "total_saving": total_base - (total_base - total_promo_saving - total_personal_saving),
            "total_payable": total_base - total_promo_saving - total_personal_saving,
        }
    )
    return result
