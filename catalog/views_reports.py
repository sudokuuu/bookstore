from datetime import date, datetime

import psycopg2
from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from catalog.auth import admin_required, get_buyer_id, get_role
from catalog.db import SCHEMA_QUOTED, execute, fetch_all, fetch_one, human_error
from catalog.services import PER_PAGE, page_number, query_without_page

STATUS_TITLES = {
    "VIP": "Привилегированный клиент",
    "Постоянный": "Постоянный клиент",
    "Новый": "Новый клиент",
}


def parse_int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


@require_GET
def reports(request):
    role = get_role(request)
    if role != "admin" and not get_buyer_id(request):
        return redirect(reverse("catalog:login") + "?next=/reports/")
    active_report = request.GET.get("report") or ""
    today = date.today()
    default_from = date(today.year, 1, 1).isoformat()
    default_to = today.isoformat()

    context = {
        "active_report": active_report,
        "date_from_default": default_from,
        "date_to_default": default_to,
        "client_id_value": (request.GET.get("client_id") or "").strip(),
        "date_from_value": (request.GET.get("date_from") or default_from).strip(),
        "date_to_value": (request.GET.get("date_to") or default_to).strip(),
        "mv_client_value": (request.GET.get("mv_client_id") or "").strip(),
    }

    if active_report == "client":
        client_id = parse_int(request.GET.get("client_id"))
        if client_id is None:
            messages.error(request, "Введите числовой код клиента.")
        else:
            try:
                rows = fetch_all(
                    f"SELECT client_name, total_spent FROM {SCHEMA_QUOTED}.get_total_spent(%s)",
                    [client_id],
                )
            except psycopg2.Error as exc:
                rows = []
                messages.error(request, human_error(exc))
            context["client_rows"] = rows
            if rows:
                total_spent = rows[0]["total_spent"]
                status_value = None
                status_note = ""
                try:
                    row = fetch_one(
                        f"SELECT {SCHEMA_QUOTED}.get_client_status(%s) AS status",
                        [client_id],
                    )
                    status_value = row["status"] if row else None
                except psycopg2.Error:
                    number = float(total_spent or 0)
                    if number > 10000:
                        status_value = "VIP"
                    elif number > 1000:
                        status_value = "Постоянный"
                    else:
                        status_value = "Новый"
                    status_note = "Статус определён по общей сумме покупок клиента."
                context["client_status"] = STATUS_TITLES.get(status_value, status_value)
                context["status_note"] = status_note
                context["client_name"] = rows[0]["client_name"]
                context["client_total"] = total_spent

    elif active_report == "books":
        client_id = parse_int(request.GET.get("books_client_id") or request.GET.get("client_id"))
        if client_id is None:
            messages.error(request, "Введите числовой код клиента.")
        else:
            context["books_client_id"] = client_id
            try:
                context["book_rows"] = fetch_all(
                    f"SELECT book_id, title, author_name, genre_name "
                    f"FROM {SCHEMA_QUOTED}.get_client_books(%s) LIMIT 100",
                    [client_id],
                )
            except psycopg2.Error as exc:
                context["book_rows"] = []
                messages.error(request, human_error(exc))

    elif active_report == "clients":
        start = parse_date(request.GET.get("date_from"))
        end = parse_date(request.GET.get("date_to"))
        if not start or not end:
            messages.error(request, "Укажите корректные даты начала и окончания периода.")
        elif start > end:
            messages.error(request, "Дата начала периода не может быть позже даты окончания.")
        else:
            page = page_number(request)
            try:
                total = fetch_one(
                    f"SELECT COUNT(*) AS cnt FROM {SCHEMA_QUOTED}.get_clients_with_sales(%s, %s)",
                    [start, end],
                )["cnt"]
                pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
                page = min(page, pages)
                offset = (page - 1) * PER_PAGE
                rows = fetch_all(
                    f"SELECT * FROM {SCHEMA_QUOTED}.get_clients_with_sales(%s, %s) "
                    "LIMIT %s OFFSET %s",
                    [start, end, PER_PAGE, offset],
                )
                context.update(
                    {
                        "clients_rows": rows,
                        "clients_total": total,
                        "page": page,
                        "pages": pages,
                        "pages_range": range(1, pages + 1),
                        "qs": query_without_page(request),
                        "clients_start": start.isoformat(),
                        "clients_end": end.isoformat(),
                    }
                )
            except psycopg2.Error as exc:
                messages.error(request, human_error(exc))

    elif active_report == "genres":
        try:
            context["genre_rows"] = fetch_all(
                f"SELECT genre_name, books_count, avg_price FROM {SCHEMA_QUOTED}.get_genre_stats() "
                "ORDER BY books_count DESC, genre_name"
            )
        except psycopg2.Error as exc:
            context["genre_rows"] = []
            messages.error(request, human_error(exc))

    if active_report == "materialized" or not active_report:
        mv_client_id = parse_int(request.GET.get("mv_client_id"))
        page = page_number(request)
        where = ""
        params = []
        if mv_client_id is not None:
            where = " WHERE client_id = %s"
            params = [mv_client_id]
        try:
            total = fetch_one(
                f'SELECT COUNT(*) AS cnt FROM {SCHEMA_QUOTED}."mv_client_orders"{where}',
                params,
            )["cnt"]
            pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
            page = min(page, pages)
            offset = (page - 1) * PER_PAGE
            rows = fetch_all(
                f'SELECT client_id, full_name, sale_id, total_amount, sale_date '
                f'FROM {SCHEMA_QUOTED}."mv_client_orders"{where} '
                f"ORDER BY client_id, sale_id LIMIT %s OFFSET %s",
                params + [PER_PAGE, offset],
            )
            context.update(
                {
                    "mv_rows": rows,
                    "mv_total": total,
                    "mv_page": page,
                    "mv_pages": pages,
                    "mv_pages_range": range(1, pages + 1),
                }
            )
        except psycopg2.Error as exc:
            messages.error(request, human_error(exc))

    context["hide_email"] = role != "admin"
    return render(request, "reports/index.html", context)


@admin_required
@require_POST
def refresh_materialized(request):
    try:
        execute(f'REFRESH MATERIALIZED VIEW {SCHEMA_QUOTED}."mv_client_orders"')
        messages.success(request, "Материализованное представление обновлено.")
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
    return redirect("/reports/?report=materialized#materialized")
