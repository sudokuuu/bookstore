from django.http import JsonResponse
from django.views.decorators.http import require_GET

from catalog.auth import login_required
from catalog.db import SCHEMA_QUOTED, fetch_all


@login_required
@require_GET
def lookup_clients(request):
    query = (request.GET.get("q") or "").strip()
    if not query:
        return JsonResponse([], safe=False)
    rows = fetch_all(
        f"SELECT client_id, full_name FROM {SCHEMA_QUOTED}.client "
        "WHERE full_name ILIKE %s OR CAST(client_id AS TEXT) = %s "
        "ORDER BY client_id LIMIT 10",
        [f"%{query}%", query],
    )
    payload = [
        {"id": row["client_id"], "label": f"{row['full_name']} (код {row['client_id']})"}
        for row in rows
    ]
    return JsonResponse(payload, safe=False)


@login_required
@require_GET
def lookup_books(request):
    query = (request.GET.get("q") or "").strip()
    if not query:
        return JsonResponse([], safe=False)
    rows = fetch_all(
        f"SELECT book_id, title, price, COALESCE(stock_quantity, 0) AS stock "
        f"FROM {SCHEMA_QUOTED}.book "
        "WHERE title ILIKE %s OR CAST(book_id AS TEXT) = %s "
        "ORDER BY book_id LIMIT 10",
        [f"%{query}%", query],
    )
    payload = []
    for row in rows:
        price = row["price"]
        price_text = f"{price:.2f}".replace(".", ",") if price is not None else "цена не указана"
        payload.append(
            {
                "id": row["book_id"],
                "label": (
                    f"{row['title']} (код {row['book_id']}) — {price_text} ₽, "
                    f"остаток {row['stock']}"
                ),
                "price": str(price) if price is not None else "",
            }
        )
    return JsonResponse(payload, safe=False)
