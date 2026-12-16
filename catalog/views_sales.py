import psycopg2
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from catalog.auth import admin_required
from catalog.db import SCHEMA_QUOTED, fetch_all, fetch_one, get_connection, human_error
from catalog.forms import SaleCreateForm, SaleItemForm
from catalog.services import PER_PAGE, page_number, query_without_page


def get_sale_or_404(sale_id):
    sale = fetch_one(
        f"SELECT s.*, c.full_name AS client_name, c.personal_discount_percent AS client_discount "
        f"FROM {SCHEMA_QUOTED}.sale s "
        f"LEFT JOIN {SCHEMA_QUOTED}.client c ON c.client_id = s.client_id "
        f"WHERE s.sale_id = %s",
        [sale_id],
    )
    if not sale:
        raise Http404("Продажа не найдена.")
    return sale


def recalc_sale_total(sale_id, cur):
    cur.execute(
        f"SELECT COALESCE(SUM(quantity * sale_price), 0) FROM {SCHEMA_QUOTED}.sale_item WHERE sale_id = %s",
        [sale_id],
    )
    total = cur.fetchone()[0]
    cur.execute(
        f"UPDATE {SCHEMA_QUOTED}.sale SET total_amount = %s WHERE sale_id = %s",
        [total, sale_id],
    )


@admin_required
@require_GET
def sale_list(request):
    sale_filter = (request.GET.get("sale_id") or "").strip()
    client_filter = (request.GET.get("client") or "").strip()
    page = page_number(request)

    conditions = []
    params = []
    if sale_filter:
        conditions.append("CAST(s.sale_id AS TEXT) = %s")
        params.append(sale_filter)
    if client_filter:
        conditions.append("c.full_name ILIKE %s")
        params.append(f"%{client_filter}%")
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

    from_clause = (
        f"FROM {SCHEMA_QUOTED}.sale s "
        f"LEFT JOIN {SCHEMA_QUOTED}.client c ON c.client_id = s.client_id"
    )
    total = fetch_one(f"SELECT COUNT(*) AS cnt {from_clause}{where}", params)["cnt"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE
    rows = fetch_all(
        f"SELECT s.sale_id, s.client_id, c.full_name AS client_name, s.sale_date, "
        f"s.total_amount, s.discounted_amount, s.is_active {from_clause}{where} "
        f"ORDER BY s.sale_id DESC LIMIT %s OFFSET %s",
        params + [PER_PAGE, offset],
    )
    return render(
        request,
        "sales/list.html",
        {
            "rows": rows,
            "sale_filter": sale_filter,
            "client_filter": client_filter,
            "total": total,
            "page": page,
            "pages": pages,
            "pages_range": range(1, pages + 1),
            "qs": query_without_page(request),
        },
    )


@admin_required
@require_POST
def sale_create(request):
    form = SaleCreateForm(request.POST)
    if not form.is_valid():
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
        return redirect("catalog:sale_list")

    data = form.cleaned_data
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"INSERT INTO {SCHEMA_QUOTED}.sale "
                    "(client_id, sale_date, total_amount, discounted_amount, is_active) "
                    "VALUES (%s, %s, 0, 0, true) RETURNING sale_id",
                    [data["client_id"], data["sale_date"]],
                )
                sale_id = cur.fetchone()[0]
        messages.success(request, f"Продажа создана. Код продажи: {sale_id}. Добавьте позиции.")
        return redirect("catalog:sale_detail", pk=sale_id)
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
        return redirect("catalog:sale_list")
    finally:
        conn.close()


@admin_required
@require_GET
def sale_detail(request, pk):
    sale = get_sale_or_404(pk)
    items = fetch_all(
        f"SELECT si.sale_item_id, si.book_id, b.title, si.quantity, si.sale_price, "
        f"si.is_discounted, (si.quantity * si.sale_price) AS line_total "
        f"FROM {SCHEMA_QUOTED}.sale_item si "
        f"JOIN {SCHEMA_QUOTED}.book b ON b.book_id = si.book_id "
        f"WHERE si.sale_id = %s ORDER BY si.sale_item_id",
        [pk],
    )
    form = SaleItemForm()
    return render(
        request,
        "sales/detail.html",
        {"sale": sale, "items": items, "form": form},
    )


@admin_required
@require_POST
def sale_item_add(request, pk):
    get_sale_or_404(pk)
    form = SaleItemForm(request.POST)
    if not form.is_valid():
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
        return redirect("catalog:sale_detail", pk=pk)

    data = form.cleaned_data
    book_id = data["book_id"]
    sale_price = data.get("sale_price")

    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                if sale_price is None:
                    cur.execute(
                        f"SELECT price FROM {SCHEMA_QUOTED}.book WHERE book_id = %s",
                        [book_id],
                    )
                    row = cur.fetchone()
                    if not row or row[0] is None:
                        messages.error(request, "У выбранной книги не указана цена. Заполните поле цены вручную.")
                        return redirect("catalog:sale_detail", pk=pk)
                    sale_price = row[0]
                cur.execute(
                    f"INSERT INTO {SCHEMA_QUOTED}.sale_item "
                    "(sale_id, book_id, quantity, sale_price, is_discounted) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    [pk, book_id, data["quantity"], sale_price, data.get("is_discounted") or False],
                )
                recalc_sale_total(pk, cur)
        messages.success(request, "Позиция добавлена в продажу.")
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
    finally:
        conn.close()
    return redirect("catalog:sale_detail", pk=pk)


@admin_required
@require_POST
def sale_item_delete(request, pk, item_id):
    get_sale_or_404(pk)
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"DELETE FROM {SCHEMA_QUOTED}.sale_item "
                    "WHERE sale_item_id = %s AND sale_id = %s",
                    [item_id, pk],
                )
                if cur.rowcount == 0:
                    messages.error(request, "Позиция не найдена.")
                else:
                    recalc_sale_total(pk, cur)
                    messages.success(request, "Позиция удалена, остаток книги возвращён на склад.")
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
    finally:
        conn.close()
    return redirect("catalog:sale_detail", pk=pk)


@admin_required
@require_POST
def sale_toggle(request, pk):
    get_sale_or_404(pk)
    try:
        conn = get_connection()
        try:
            with conn:
                with conn.cursor() as cur:
                    cur.execute(
                        f"UPDATE {SCHEMA_QUOTED}.sale SET is_active = NOT is_active WHERE sale_id = %s",
                        [pk],
                    )
            messages.success(request, "Статус продажи изменён.")
        finally:
            conn.close()
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
    return redirect("catalog:sale_detail", pk=pk)


@admin_required
@require_POST
def sale_delete(request, pk):
    get_sale_or_404(pk)
    try:
        conn = get_connection()
        try:
            with conn:
                with conn.cursor() as cur:
                    cur.execute(
                        f"DELETE FROM {SCHEMA_QUOTED}.sale WHERE sale_id = %s",
                        [pk],
                    )
            messages.success(request, "Продажа удалена вместе с позициями.")
            return redirect("catalog:sale_list")
        finally:
            conn.close()
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
        return redirect("catalog:sale_detail", pk=pk)
