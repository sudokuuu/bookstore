import psycopg2
from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from catalog.auth import clear_buyer_cookie, get_buyer_id
from catalog.cart import (
    MAX_QTY,
    build_cart,
    get_cart_items,
    save_cart,
)
from catalog.db import SCHEMA_QUOTED, fetch_one, get_connection, human_error
from catalog.loyalty import discount_for_total


def safe_next_url(value):
    if value and value.startswith("/") and not value.startswith("//"):
        return value
    return ""


def parse_int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


@require_GET
def cart_view(request):
    cart = build_cart(request)
    return render(request, "cart/index.html", {"cart": cart})


@require_POST
def cart_add(request):
    next_url = safe_next_url(request.POST.get("next"))
    book_id = parse_int(request.POST.get("book_id"))
    quantity = parse_int(request.POST.get("quantity")) or 1

    if not book_id:
        messages.error(request, "Книга не выбрана.")
        return redirect(next_url or "catalog:cart")

    book = fetch_one(
        f"SELECT book_id, title, stock_quantity FROM {SCHEMA_QUOTED}.book WHERE book_id = %s",
        [book_id],
    )
    if not book:
        messages.error(request, "Книга не найдена.")
        return redirect(next_url or "catalog:cart")

    available = int(book["stock_quantity"] or 0)
    if available <= 0:
        messages.error(request, "Этой книги сейчас нет в наличии.")
        response = redirect(next_url or "catalog:cart")
        return response

    quantity = max(1, min(MAX_QTY, quantity))
    items = get_cart_items(request)
    existing = next((item for item in items if item["book_id"] == book_id), None)
    current = existing["quantity"] if existing else 0
    desired = current + quantity
    if desired > available:
        desired = available
        if current >= available:
            messages.warning(request, f"В корзине уже максимальное доступное количество: {available} экз.")
        else:
            messages.warning(request, f"Добавлено доступное количество: {available} экз. (больше нет на складе).")
    else:
        messages.success(request, "Книга добавлена в корзину.")

    if existing:
        existing["quantity"] = desired
    else:
        items.append({"book_id": book_id, "quantity": desired})

    response = redirect(next_url or "catalog:cart")
    save_cart(response, items)
    return response


@require_POST
def cart_update(request):
    book_id = parse_int(request.POST.get("book_id"))
    quantity = parse_int(request.POST.get("quantity"))
    items = get_cart_items(request)
    if book_id and quantity is not None:
        if quantity <= 0:
            items = [item for item in items if item["book_id"] != book_id]
        else:
            quantity = min(MAX_QTY, quantity)
            for item in items:
                if item["book_id"] == book_id:
                    item["quantity"] = quantity
                    break
        messages.success(request, "Количество обновлено.")
    response = redirect("catalog:cart")
    save_cart(response, items)
    return response


@require_POST
def cart_remove(request):
    book_id = parse_int(request.POST.get("book_id"))
    mode = request.POST.get("mode") or "all"
    if not book_id:
        return redirect("catalog:cart")
    items = get_cart_items(request)
    target = next((item for item in items if item["book_id"] == book_id), None)
    if not target:
        return redirect("catalog:cart")
    if mode == "one" and target["quantity"] > 1:
        target["quantity"] -= 1
        messages.success(request, "Удалена одна штука книги из корзины.")
    else:
        items = [item for item in items if item["book_id"] != book_id]
        if mode == "one":
            messages.success(request, "Книга удалена из корзины.")
        else:
            messages.success(request, "Строка удалена из корзины.")
    response = redirect("catalog:cart")
    save_cart(response, items)
    return response


@require_POST
def cart_clear(request):
    response = redirect("catalog:cart")
    save_cart(response, [])
    messages.success(request, "Корзина очищена.")
    return response


@require_POST
def cart_checkout(request):
    buyer_id = get_buyer_id(request)
    if not buyer_id:
        messages.error(request, "Войдите или зарегистрируйтесь, чтобы оформить заказ.")
        return redirect(reverse("catalog:login") + "?next=/cart/")

    buyer = fetch_one(
        f"SELECT client_id, full_name, personal_discount_percent "
        f"FROM {SCHEMA_QUOTED}.client WHERE client_id = %s",
        [buyer_id],
    )
    if not buyer:
        response = redirect(reverse("catalog:login") + "?next=/cart/")
        clear_buyer_cookie(response)
        return response

    cart = build_cart(request)
    if not cart["items"]:
        messages.error(request, "Корзина пуста.")
        return redirect("catalog:cart")

    errors = []
    for item in cart["items"]:
        if item["quantity"] > item["stock_available"]:
            errors.append(
                f"Недостаточно книг на складе: «{item['title']}». В наличии: {item['stock_available']}."
            )
    if errors:
        for error in errors:
            messages.error(request, error)
        return redirect("catalog:cart")

    current_discount = int(buyer["personal_discount_percent"] or 0)
    discount_upgraded = 0
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"INSERT INTO {SCHEMA_QUOTED}.sale "
                    "(client_id, sale_date, total_amount, discounted_amount, is_active) "
                    "VALUES (%s, CURRENT_DATE, %s, %s, true) RETURNING sale_id",
                    [buyer_id, cart["total_payable"], cart["total_saving"]],
                )
                sale_id = cur.fetchone()[0]
                for item in cart["items"]:
                    cur.execute(
                        f"INSERT INTO {SCHEMA_QUOTED}.sale_item "
                        "(sale_id, book_id, quantity, sale_price, is_discounted) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        [
                            sale_id,
                            item["book_id"],
                            item["quantity"],
                            item["final_price"],
                            item["discounted"],
                        ],
                    )
                cur.execute(
                    f"SELECT COALESCE(SUM(total_amount), 0) FROM {SCHEMA_QUOTED}.sale "
                    "WHERE client_id = %s",
                    [buyer_id],
                )
                total_spent = cur.fetchone()[0]
                earned = discount_for_total(total_spent)
                if earned > current_discount:
                    cur.execute(
                        f"UPDATE {SCHEMA_QUOTED}.client SET personal_discount_percent = %s "
                        "WHERE client_id = %s",
                        [earned, buyer_id],
                    )
                    discount_upgraded = earned
        response = redirect("catalog:buyer_account")
        save_cart(response, [])
        messages.success(request, f"Заказ оформлен. Номер продажи: {sale_id}.")
        if discount_upgraded:
            messages.success(
                request,
                f"Ваша персональная скидка увеличена до {discount_upgraded} %.",
            )
        return response
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
        return redirect("catalog:cart")
    finally:
        conn.close()
