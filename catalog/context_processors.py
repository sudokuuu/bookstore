from catalog.auth import get_buyer_id, get_role
from catalog.cart import cart_quantity
from catalog.db import SCHEMA_QUOTED, fetch_one


def role_context(request):
    role = get_role(request)
    buyer_id = get_buyer_id(request)
    buyer_name = ""
    buyer_discount = 0
    if buyer_id:
        try:
            row = fetch_one(
                f"SELECT full_name, personal_discount_percent FROM {SCHEMA_QUOTED}.client "
                "WHERE client_id = %s",
                [buyer_id],
            )
        except Exception:
            row = None
        if row:
            buyer_name = row["full_name"]
            buyer_discount = int(row["personal_discount_percent"] or 0)
        else:
            buyer_id = None
    return {
        "role": role,
        "is_admin": role == "admin",
        "buyer_id": buyer_id,
        "buyer_name": buyer_name,
        "buyer_discount": buyer_discount,
        "cart_count": cart_quantity(request),
    }
