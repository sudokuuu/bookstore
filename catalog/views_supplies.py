import psycopg2
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from catalog.auth import admin_required
from catalog.db import SCHEMA_QUOTED, fetch_all, fetch_one, get_connection, human_error
from catalog.forms import SupplyCreateForm, SupplyItemForm
from catalog.services import PER_PAGE, page_number, query_without_page


def supplier_choices():
    rows = fetch_all(f"SELECT supplier_id, name FROM {SCHEMA_QUOTED}.supplier ORDER BY name")
    return [(str(r["supplier_id"]), r["name"]) for r in rows]


def get_supply_or_404(supply_id):
    supply = fetch_one(
        f"SELECT s.*, sp.name AS supplier_name, sp.phone AS supplier_phone "
        f"FROM {SCHEMA_QUOTED}.supply s "
        f"LEFT JOIN {SCHEMA_QUOTED}.supplier sp ON sp.supplier_id = s.supplier_id "
        f"WHERE s.supply_id = %s",
        [supply_id],
    )
    if not supply:
        raise Http404("Поставка не найдена.")
    return supply


def recalc_supply_total(supply_id, cur):
    cur.execute(
        f"SELECT COALESCE(SUM(quantity * purchase_price), 0) FROM {SCHEMA_QUOTED}.supply_item WHERE supply_id = %s",
        [supply_id],
    )
    total = cur.fetchone()[0]
    cur.execute(
        f"UPDATE {SCHEMA_QUOTED}.supply SET total_amount = %s WHERE supply_id = %s",
        [total, supply_id],
    )


@admin_required
@require_GET
def supply_list(request):
    supply_filter = (request.GET.get("supply_id") or "").strip()
    supplier_filter = (request.GET.get("supplier") or "").strip()
    page = page_number(request)

    conditions = []
    params = []
    if supply_filter:
        conditions.append("CAST(s.supply_id AS TEXT) = %s")
        params.append(supply_filter)
    if supplier_filter:
        conditions.append("sp.name ILIKE %s")
        params.append(f"%{supplier_filter}%")
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

    from_clause = (
        f"FROM {SCHEMA_QUOTED}.supply s "
        f"LEFT JOIN {SCHEMA_QUOTED}.supplier sp ON sp.supplier_id = s.supplier_id"
    )
    total = fetch_one(f"SELECT COUNT(*) AS cnt {from_clause}{where}", params)["cnt"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE
    rows = fetch_all(
        f"SELECT s.supply_id, sp.name AS supplier_name, s.supply_date, s.total_amount "
        f"{from_clause}{where} ORDER BY s.supply_id DESC LIMIT %s OFFSET %s",
        params + [PER_PAGE, offset],
    )
    return render(
        request,
        "supplies/list.html",
        {
            "rows": rows,
            "supply_filter": supply_filter,
            "supplier_filter": supplier_filter,
            "supplier_options": supplier_choices(),
            "total": total,
            "page": page,
            "pages": pages,
            "pages_range": range(1, pages + 1),
            "qs": query_without_page(request),
        },
    )


@admin_required
@require_POST
def supply_create(request):
    form = SupplyCreateForm(request.POST, choices=supplier_choices())
    if not form.is_valid():
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
        return redirect("catalog:supply_list")

    data = form.cleaned_data
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"INSERT INTO {SCHEMA_QUOTED}.supply (supplier_id, supply_date, total_amount) "
                    "VALUES (%s, %s, 0) RETURNING supply_id",
                    [data["supplier_id"], data["supply_date"]],
                )
                supply_id = cur.fetchone()[0]
        messages.success(request, f"Поставка создана. Код поставки: {supply_id}. Добавьте позиции.")
        return redirect("catalog:supply_detail", pk=supply_id)
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
        return redirect("catalog:supply_list")
    finally:
        conn.close()


@admin_required
@require_GET
def supply_detail(request, pk):
    supply = get_supply_or_404(pk)
    items = fetch_all(
        f"SELECT si.supply_item_id, si.book_id, b.title, si.quantity, si.purchase_price, "
        f"(si.quantity * si.purchase_price) AS line_total "
        f"FROM {SCHEMA_QUOTED}.supply_item si "
        f"JOIN {SCHEMA_QUOTED}.book b ON b.book_id = si.book_id "
        f"WHERE si.supply_id = %s ORDER BY si.supply_item_id",
        [pk],
    )
    form = SupplyItemForm()
    return render(
        request,
        "supplies/detail.html",
        {"supply": supply, "items": items, "form": form},
    )


@admin_required
@require_POST
def supply_item_add(request, pk):
    get_supply_or_404(pk)
    form = SupplyItemForm(request.POST)
    if not form.is_valid():
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
        return redirect("catalog:supply_detail", pk=pk)

    data = form.cleaned_data
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"INSERT INTO {SCHEMA_QUOTED}.supply_item "
                    "(supply_id, book_id, quantity, purchase_price) VALUES (%s, %s, %s, %s)",
                    [pk, data["book_id"], data["quantity"], data["purchase_price"]],
                )
                recalc_supply_total(pk, cur)
        messages.success(request, "Позиция поставки добавлена.")
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
    finally:
        conn.close()
    return redirect("catalog:supply_detail", pk=pk)


@admin_required
@require_POST
def supply_item_delete(request, pk, item_id):
    get_supply_or_404(pk)
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"DELETE FROM {SCHEMA_QUOTED}.supply_item "
                    "WHERE supply_item_id = %s AND supply_id = %s",
                    [item_id, pk],
                )
                if cur.rowcount == 0:
                    messages.error(request, "Позиция не найдена.")
                else:
                    recalc_supply_total(pk, cur)
                    messages.success(request, "Позиция поставки удалена.")
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
    finally:
        conn.close()
    return redirect("catalog:supply_detail", pk=pk)


@admin_required
@require_POST
def supply_delete(request, pk):
    get_supply_or_404(pk)
    try:
        conn = get_connection()
        try:
            with conn:
                with conn.cursor() as cur:
                    cur.execute(f"DELETE FROM {SCHEMA_QUOTED}.supply WHERE supply_id = %s", [pk])
            messages.success(request, "Поставка удалена вместе с позициями.")
            return redirect("catalog:supply_list")
        finally:
            conn.close()
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
        return redirect("catalog:supply_detail", pk=pk)
