from decimal import Decimal, ROUND_HALF_UP

from catalog.db import SCHEMA_QUOTED, fetch_one

DISCOUNT_LEVELS = [
    (Decimal("5000"), 5),
    (Decimal("15000"), 10),
    (Decimal("30000"), 15),
    (Decimal("50000"), 20),
]


def discount_for_total(total):
    value = Decimal(str(total or 0))
    result = 0
    for threshold, percent in DISCOUNT_LEVELS:
        if value >= threshold:
            result = percent
    return result


def client_total_spent(client_id):
    row = fetch_one(
        f"SELECT COALESCE(SUM(total_amount), 0) AS total "
        f"FROM {SCHEMA_QUOTED}.sale WHERE client_id = %s",
        [client_id],
    )
    total = Decimal(str(row["total"] or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return total


def next_level_info(total, current_percent):
    value = Decimal(str(total or 0))
    current = int(current_percent or 0)
    for threshold, percent in DISCOUNT_LEVELS:
        if percent > current and value < threshold:
            return {
                "threshold": threshold,
                "percent": percent,
                "remaining": (threshold - value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            }
    return None


def discount_levels_list():
    return [{"threshold": threshold, "percent": percent} for threshold, percent in DISCOUNT_LEVELS]
