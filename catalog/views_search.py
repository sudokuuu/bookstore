from decimal import Decimal, InvalidOperation

import psycopg2
from django.contrib import messages
from django.shortcuts import render
from django.views.decorators.http import require_GET

from catalog.auth import get_buyer_id, get_role
from catalog.cart import active_promo_map
from catalog.db import SCHEMA_QUOTED, fetch_all, fetch_one
from catalog.services import PER_PAGE, page_number, query_without_page


def parse_decimal(value):
    if value is None or str(value).strip() == "":
        return None
    try:
        return Decimal(str(value).replace(",", ".").strip())
    except (InvalidOperation, ValueError):
        return None


def parse_int(value):
    if value is None or str(value).strip() == "":
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def buyer_personal_discount(request):
    buyer_id = get_buyer_id(request)
    if not buyer_id:
        return 0
    row = fetch_one(
        f"SELECT personal_discount_percent FROM {SCHEMA_QUOTED}.client WHERE client_id = %s",
        [buyer_id],
    )
    return int(row["personal_discount_percent"] or 0) if row else 0


@require_GET
def search(request):
    role = get_role(request)
    params = {
        "title": (request.GET.get("title") or "").strip(),
        "author": (request.GET.get("author") or "").strip(),
        "genre_id": (request.GET.get("genre_id") or "").strip(),
        "publisher_id": (request.GET.get("publisher_id") or "").strip(),
        "price_min": (request.GET.get("price_min") or "").strip(),
        "price_max": (request.GET.get("price_max") or "").strip(),
        "year_min": (request.GET.get("year_min") or "").strip(),
        "year_max": (request.GET.get("year_max") or "").strip(),
    }
    submitted = any(request.GET.get(key) for key in params)

    genres = fetch_all(f"SELECT genre_id, name FROM {SCHEMA_QUOTED}.genre ORDER BY name")
    publishers = fetch_all(
        f"SELECT publisher_id, name FROM {SCHEMA_QUOTED}.publisher ORDER BY name"
    )

    context = {
        "params": params,
        "genres": genres,
        "publishers": publishers,
        "submitted": submitted,
        "rows": [],
        "total": 0,
    }

    if not submitted:
        return render(request, "search/index.html", context)

    warnings = []
    conditions = []
    sql_params = []

    title = params["title"]
    author = params["author"]
    genre_id = parse_int(params["genre_id"])
    publisher_id = parse_int(params["publisher_id"])

    if params["genre_id"] and genre_id is None:
        warnings.append("Код жанра указан неверно.")
        genre_id = None
    if params["publisher_id"] and publisher_id is None:
        warnings.append("Код издательства указан неверно.")
        publisher_id = None

    publisher_stats = None
    if publisher_id is not None and role == "admin":
        publisher_row = fetch_one(
            f"SELECT name FROM {SCHEMA_QUOTED}.publisher WHERE publisher_id = %s",
            [publisher_id],
        )
        if publisher_row:
            publisher_stats = fetch_one(
                f'SELECT publisher_name, books_count, avg_price '
                f'FROM {SCHEMA_QUOTED}."view_publisher_stats" WHERE publisher_name = %s',
                [publisher_row["name"]],
            )

    price_min = parse_decimal(params["price_min"])
    price_max = parse_decimal(params["price_max"])
    year_min = parse_int(params["year_min"])
    year_max = parse_int(params["year_max"])
    for key, value in (
        ("price_min", price_min),
        ("price_max", price_max),
        ("year_min", year_min),
        ("year_max", year_max),
    ):
        if params[key] and value is None:
            warnings.append("Один из числовых фильтров указан неверно и не применён.")

    for warning in warnings:
        messages.warning(request, warning)

    page = page_number(request)

    if title:
        conditions.append("b.title ILIKE %s")
        sql_params.append(f"%{title}%")
    if author:
        conditions.append(
            "EXISTS (SELECT 1 FROM "
            f"{SCHEMA_QUOTED}.book_author ba JOIN {SCHEMA_QUOTED}.author a ON a.author_id = ba.author_id "
            "WHERE ba.book_id = b.book_id AND a.full_name ILIKE %s)"
        )
        sql_params.append(f"%{author}%")
    if genre_id is not None:
        conditions.append(
            "EXISTS (SELECT 1 FROM "
            f"{SCHEMA_QUOTED}.book_genre bg WHERE bg.book_id = b.book_id AND bg.genre_id = %s)"
        )
        sql_params.append(genre_id)
    if publisher_id is not None:
        conditions.append("b.publisher_id = %s")
        sql_params.append(publisher_id)
    if price_min is not None:
        conditions.append("b.price >= %s")
        sql_params.append(price_min)
    if price_max is not None:
        conditions.append("b.price <= %s")
        sql_params.append(price_max)
    if year_min is not None:
        conditions.append("b.publication_year >= %s")
        sql_params.append(year_min)
    if year_max is not None:
        conditions.append("b.publication_year <= %s")
        sql_params.append(year_max)

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    from_clause = (
        f"FROM {SCHEMA_QUOTED}.book b "
        f"LEFT JOIN {SCHEMA_QUOTED}.publisher p ON p.publisher_id = b.publisher_id"
    )
    columns = [
        ("book_id", "Код"),
        ("title", "Название"),
        ("authors", "Авторы"),
        ("genres", "Жанры"),
        ("publisher_name", "Издательство"),
        ("price", "Цена, ₽"),
        ("promo_discount", "Действующая скидка"),
        ("publication_year", "Год издания"),
        ("availability", "Наличие"),
    ]
    try:
        total = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {SCHEMA_QUOTED}.book b "
            f"LEFT JOIN {SCHEMA_QUOTED}.publisher p ON p.publisher_id = b.publisher_id{where}",
            list(sql_params),
        )["cnt"]
        pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
        page = min(page, pages)
        offset = (page - 1) * PER_PAGE
        rows = fetch_all(
            f"SELECT b.book_id, b.title, b.price, b.publication_year, p.name AS publisher_name, "
            f"(SELECT string_agg(a.full_name, ', ' ORDER BY a.full_name) "
            f" FROM {SCHEMA_QUOTED}.book_author ba "
            f" JOIN {SCHEMA_QUOTED}.author a ON a.author_id = ba.author_id "
            f" WHERE ba.book_id = b.book_id) AS authors, "
            f"(SELECT string_agg(g.name, ', ' ORDER BY g.name) "
            f" FROM {SCHEMA_QUOTED}.book_genre bg "
            f" JOIN {SCHEMA_QUOTED}.genre g ON g.genre_id = bg.genre_id "
            f" WHERE bg.book_id = b.book_id) AS genres, "
            f"CASE WHEN COALESCE(b.stock_quantity, 0) > 0 THEN 'В наличии' ELSE 'Нет в наличии' END AS availability "
            f"{from_clause}{where} ORDER BY b.book_id LIMIT %s OFFSET %s",
            list(sql_params) + [PER_PAGE, offset],
        )
        context.update(
            {
                "rows": rows,
                "total": total,
                "page": page,
                "pages": pages,
                "pages_range": range(1, pages + 1),
                "qs": query_without_page(request),
            }
        )
    except psycopg2.Error:
        messages.error(request, "Не удалось выполнить поиск. Проверьте параметры запроса.")
        context["total"] = 0
    context["columns"] = columns

    rows = context.get("rows") or []
    personal_percent = 0 if role == "admin" else buyer_personal_discount(request)
    if rows:
        promo_map = active_promo_map([row["book_id"] for row in rows])
        for row in rows:
            promo_percent = promo_map.get(row["book_id"], 0)
            parts = []
            if promo_percent:
                parts.append(f"{promo_percent} % по акции")
            if personal_percent:
                parts.append(f"{personal_percent} % персональная")
            row["promo_discount"] = "; ".join(parts) if parts else "—"
        context["rows"] = rows

    context["publisher_stats"] = publisher_stats
    return render(request, "search/index.html", context)
