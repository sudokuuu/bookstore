from decimal import Decimal, ROUND_HALF_UP

from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET

from catalog.db import SCHEMA_QUOTED, fetch_all, fetch_one
from catalog.services import PER_PAGE, page_number, query_without_page


def promo_price(price, discount_percent):
    base = Decimal(str(price or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    discount = Decimal(str(discount_percent or 0))
    value = (base * (Decimal("100") - discount) / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return max(Decimal("0.01"), value)


@require_GET
def promotions_index(request):
    promotions = fetch_all(
        f"SELECT p.promotion_id, p.name, p.discount_percent, p.start_date, p.end_date, p.terms, "
        f"(SELECT COUNT(DISTINCT bp.book_id) FROM {SCHEMA_QUOTED}.book_promotion bp "
        " WHERE bp.promotion_id = p.promotion_id) AS books_count "
        f"FROM {SCHEMA_QUOTED}.promotion p "
        "WHERE (p.start_date IS NULL OR p.start_date::date <= CURRENT_DATE) "
        "AND (p.end_date IS NULL OR p.end_date::date >= CURRENT_DATE) "
        "ORDER BY p.end_date NULLS LAST, p.promotion_id"
    )
    for promotion in promotions:
        books = fetch_all(
            f"SELECT DISTINCT b.book_id, b.title, b.price "
            f"FROM {SCHEMA_QUOTED}.book_promotion bp "
            f"JOIN {SCHEMA_QUOTED}.book b ON b.book_id = bp.book_id "
            "WHERE bp.promotion_id = %s ORDER BY b.book_id LIMIT 4",
            [promotion["promotion_id"]],
        )
        for book in books:
            book["promo_price"] = promo_price(book["price"], promotion["discount_percent"])
        promotion["books"] = books
    return render(request, "promotions/index.html", {"promotions": promotions})


@require_GET
def promotion_detail(request, pk):
    promotion = fetch_one(
        f"SELECT promotion_id, name, discount_percent, start_date, end_date, terms "
        f"FROM {SCHEMA_QUOTED}.promotion WHERE promotion_id = %s "
        "AND (start_date IS NULL OR start_date::date <= CURRENT_DATE) "
        "AND (end_date IS NULL OR end_date::date >= CURRENT_DATE)",
        [pk],
    )
    if not promotion:
        raise Http404("Акция не найдена или уже завершилась.")

    query = (request.GET.get("q") or "").strip()
    page = page_number(request)
    where = "AND (%s = '' OR b.title ILIKE %s)"
    params = [pk, query, f"%{query}%"]
    total = fetch_one(
        f"SELECT COUNT(DISTINCT b.book_id) AS cnt "
        f"FROM {SCHEMA_QUOTED}.book_promotion bp "
        f"JOIN {SCHEMA_QUOTED}.book b ON b.book_id = bp.book_id "
        f"WHERE bp.promotion_id = %s {where}",
        params,
    )["cnt"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE
    rows = fetch_all(
        f"SELECT DISTINCT b.book_id, b.title, b.price, b.stock_quantity, "
        f"(SELECT string_agg(a.full_name, ', ' ORDER BY a.full_name) "
        f" FROM {SCHEMA_QUOTED}.book_author ba "
        f" JOIN {SCHEMA_QUOTED}.author a ON a.author_id = ba.author_id "
        " WHERE ba.book_id = b.book_id) AS authors, "
        f"(SELECT string_agg(g.name, ', ' ORDER BY g.name) "
        f" FROM {SCHEMA_QUOTED}.book_genre bg "
        f" JOIN {SCHEMA_QUOTED}.genre g ON g.genre_id = bg.genre_id "
        " WHERE bg.book_id = b.book_id) AS genres "
        f"FROM {SCHEMA_QUOTED}.book_promotion bp "
        f"JOIN {SCHEMA_QUOTED}.book b ON b.book_id = bp.book_id "
        f"WHERE bp.promotion_id = %s {where} "
        "ORDER BY b.book_id LIMIT %s OFFSET %s",
        params + [PER_PAGE, offset],
    )
    for row in rows:
        row["promo_price"] = promo_price(row["price"], promotion["discount_percent"])
        row["in_stock"] = int(row["stock_quantity"] or 0) > 0

    return render(
        request,
        "promotions/detail.html",
        {
            "promotion": promotion,
            "rows": rows,
            "query": query,
            "total": total,
            "page": page,
            "pages": pages,
            "pages_range": range(1, pages + 1),
            "qs": query_without_page(request),
        },
    )
