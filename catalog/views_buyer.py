import psycopg2
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from catalog.auth import (
    clear_buyer_cookie,
    get_buyer_id,
    get_role,
    set_buyer_cookie,
)
from catalog.db import (
    SCHEMA_QUOTED,
    execute,
    execute_returning,
    fetch_all,
    fetch_one,
    human_error,
)
from catalog.buyer_auth import set_buyer_password, verify_buyer_password
from catalog.views_promotions import promo_price
from catalog.forms import (
    BuyerPasswordForm,
    BuyerProfileForm,
    BuyerRegistrationForm,
)
from catalog.loyalty import (
    client_total_spent,
    discount_levels_list,
    next_level_info,
)
from catalog.services import (
    PER_PAGE,
    normalize_phone_digits,
    page_number,
    query_without_page,
)


def safe_next_url(value):
    if value and value.startswith("/") and not value.startswith("//"):
        return value
    return ""


@require_http_methods(["GET", "POST"])
def buyer_register(request):
    if get_role(request):
        return redirect("catalog:home")

    next_url = safe_next_url(request.GET.get("next") or request.POST.get("next") or "")
    if request.method == "GET" and get_buyer_id(request):
        return redirect(next_url or "catalog:buyer_account")

    form = BuyerRegistrationForm(request.POST or None)
    error = None

    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        full_name = data["full_name"].strip()
        email = data["email"].strip().lower()
        digits = normalize_phone_digits(data["phone"])
        if len(digits) != 11 or not digits.startswith("7"):
            error = "Укажите корректный телефон в формате +7XXXXXXXXXX."
        else:
            existing = fetch_one(
                f"SELECT client_id FROM {SCHEMA_QUOTED}.client "
                "WHERE lower(COALESCE(email, '')) = lower(%s) "
                "OR regexp_replace(COALESCE(phone, ''), '[^0-9]', '', 'g') = %s "
                "LIMIT 1",
                [email, digits],
            )
            if existing:
                error = "Клиент с такой электронной почтой или телефоном уже зарегистрирован. Войдите в систему."
            else:
                try:
                    client_id = execute_returning(
                        f"INSERT INTO {SCHEMA_QUOTED}.client "
                        "(full_name, phone, email, personal_discount_percent) "
                        "VALUES (%s, %s, %s, 0) RETURNING client_id",
                        [full_name, "+" + digits, email],
                    )
                    set_buyer_password(client_id, data["password"])
                    response = redirect(next_url or "catalog:buyer_account")
                    set_buyer_cookie(response, client_id)
                    messages.success(request, "Регистрация выполнена. Вы вошли как покупатель.")
                    return response
                except psycopg2.Error as exc:
                    error = human_error(exc)

    return render(
        request,
        "buyer/register.html",
        {"form": form, "error": error, "next": next_url},
    )


@require_http_methods(["GET", "POST"])
def buyer_edit(request):
    buyer_id = get_buyer_id(request)
    if not buyer_id:
        if get_role(request) == "admin":
            return redirect("catalog:home")
        return redirect(reverse("catalog:login") + "?next=/buyer/edit/")

    buyer = fetch_one(
        f"SELECT client_id, full_name, phone, email, personal_discount_percent "
        f"FROM {SCHEMA_QUOTED}.client WHERE client_id = %s",
        [buyer_id],
    )
    if not buyer:
        response = redirect(reverse("catalog:login") + "?next=/buyer/edit/")
        clear_buyer_cookie(response)
        return response

    profile_form = BuyerProfileForm(
        initial={
            "full_name": buyer["full_name"],
            "phone": buyer["phone"] or "",
            "email": buyer["email"] or "",
        }
    )
    password_form = BuyerPasswordForm()

    if request.method == "POST":
        form_type = request.POST.get("form_type")
        if form_type == "password":
            password_form = BuyerPasswordForm(request.POST)
            if password_form.is_valid():
                data = password_form.cleaned_data
                if not verify_buyer_password(buyer_id, data["current_password"]):
                    messages.error(request, "Текущий пароль указан неверно.")
                else:
                    set_buyer_password(buyer_id, data["new_password"])
                    messages.success(request, "Пароль изменён.")
                    return redirect("catalog:buyer_edit")
        else:
            profile_form = BuyerProfileForm(request.POST)
            if profile_form.is_valid():
                data = profile_form.cleaned_data
                full_name = data["full_name"].strip()
                phone = data["phone"]
                email = data["email"].strip().lower()
                digits = normalize_phone_digits(phone)
                existing = fetch_one(
                    f"SELECT client_id FROM {SCHEMA_QUOTED}.client "
                    "WHERE client_id <> %s AND (lower(COALESCE(email, '')) = lower(%s) "
                    "OR regexp_replace(COALESCE(phone, ''), '[^0-9]', '', 'g') = %s) LIMIT 1",
                    [buyer_id, email, digits],
                )
                if existing:
                    messages.error(
                        request,
                        "Такая электронная почта или телефон уже используются другим покупателем.",
                    )
                else:
                    try:
                        execute(
                            f"UPDATE {SCHEMA_QUOTED}.client "
                            "SET full_name = %s, phone = %s, email = %s WHERE client_id = %s",
                            [full_name, phone, email, buyer_id],
                        )
                        messages.success(request, "Данные аккаунта сохранены.")
                        return redirect("catalog:buyer_edit")
                    except psycopg2.Error as exc:
                        messages.error(request, human_error(exc))

    total_spent = client_total_spent(buyer_id)
    next_level = next_level_info(total_spent, buyer["personal_discount_percent"])
    return render(
        request,
        "buyer/edit.html",
        {
            "buyer": buyer,
            "profile_form": profile_form,
            "password_form": password_form,
            "total_spent": total_spent,
            "next_level": next_level,
            "levels": discount_levels_list(),
        },
    )


@require_GET
def buyer_logout(request):
    response = redirect("catalog:home")
    clear_buyer_cookie(response)
    return response


@require_GET
def buyer_account(request):
    buyer_id = get_buyer_id(request)
    if not buyer_id:
        if get_role(request) == "admin":
            return redirect("catalog:home")
        return redirect(reverse("catalog:login") + "?next=/buyer/")

    buyer = fetch_one(
        f"SELECT client_id, full_name, phone, email, personal_discount_percent "
        f"FROM {SCHEMA_QUOTED}.client WHERE client_id = %s",
        [buyer_id],
    )
    if not buyer:
        response = redirect("catalog:login")
        clear_buyer_cookie(response)
        return response

    page = page_number(request)
    total = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {SCHEMA_QUOTED}.sale WHERE client_id = %s",
        [buyer_id],
    )["cnt"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE
    sale_rows = fetch_all(
        f"SELECT sale_id, sale_date, total_amount, discounted_amount, is_active "
        f"FROM {SCHEMA_QUOTED}.sale WHERE client_id = %s "
        "ORDER BY sale_date DESC, sale_id DESC LIMIT %s OFFSET %s",
        [buyer_id, PER_PAGE, offset],
    )
    orders = []
    for sale in sale_rows:
        items = fetch_all(
            f"SELECT si.book_id, b.title, si.quantity, "
            f"EXISTS (SELECT 1 FROM {SCHEMA_QUOTED}.review r "
            f" JOIN {SCHEMA_QUOTED}.sale_item rsi ON rsi.sale_item_id = r.sale_item_id "
            f" JOIN {SCHEMA_QUOTED}.sale rs ON rs.sale_id = rsi.sale_id "
            " WHERE r.client_id = %s AND rsi.book_id = si.book_id) AS book_reviewed "
            f"FROM {SCHEMA_QUOTED}.sale_item si "
            f"JOIN {SCHEMA_QUOTED}.book b ON b.book_id = si.book_id "
            "WHERE si.sale_id = %s ORDER BY si.sale_item_id",
            [buyer_id, sale["sale_id"]],
        )
        orders.append({**sale, "items": items})

    total_spent = client_total_spent(buyer_id)
    next_level = next_level_info(total_spent, buyer["personal_discount_percent"])
    return render(
        request,
        "buyer/account.html",
        {
            "buyer": buyer,
            "orders": orders,
            "total": total,
            "page": page,
            "pages": pages,
            "pages_range": range(1, pages + 1),
            "qs": query_without_page(request),
            "total_spent": total_spent,
            "next_level": next_level,
            "levels": discount_levels_list(),
        },
    )


def get_book_or_404(book_id):
    book = fetch_one(
        f"SELECT b.book_id, b.title, b.price, b.publication_year, b.page_count, "
        f"b.stock_quantity, p.name AS publisher_name, l.name AS language_name "
        f"FROM {SCHEMA_QUOTED}.book b "
        f"LEFT JOIN {SCHEMA_QUOTED}.publisher p ON p.publisher_id = b.publisher_id "
        f"LEFT JOIN {SCHEMA_QUOTED}.book_language l ON l.language_id = b.language_id "
        "WHERE b.book_id = %s",
        [book_id],
    )
    if not book:
        raise Http404("Книга не найдена.")
    detail_rows = fetch_all(
        f'SELECT author_name, genre_name FROM {SCHEMA_QUOTED}."view_book_details" '
        "WHERE book_id = %s ORDER BY author_name, genre_name",
        [book_id],
    )
    authors = sorted({row["author_name"] for row in detail_rows if row["author_name"]})
    genres = sorted({row["genre_name"] for row in detail_rows if row["genre_name"]})
    book["authors"] = ", ".join(authors) if authors else "—"
    book["genres"] = ", ".join(genres) if genres else "—"
    return book


def buyer_purchase_status(buyer_id, book_id):
    purchased = fetch_one(
        f"SELECT si.sale_item_id FROM {SCHEMA_QUOTED}.sale s "
        f"JOIN {SCHEMA_QUOTED}.sale_item si ON si.sale_id = s.sale_id "
        "WHERE s.client_id = %s AND si.book_id = %s "
        "ORDER BY s.sale_date DESC, si.sale_item_id DESC LIMIT 1",
        [buyer_id, book_id],
    )
    if not purchased:
        return False, False
    reviewed = fetch_one(
        f"SELECT r.review_id FROM {SCHEMA_QUOTED}.review r "
        f"JOIN {SCHEMA_QUOTED}.sale_item si ON si.sale_item_id = r.sale_item_id "
        f"JOIN {SCHEMA_QUOTED}.sale s ON s.sale_id = si.sale_id "
        "WHERE s.client_id = %s AND si.book_id = %s LIMIT 1",
        [buyer_id, book_id],
    )
    return True, bool(reviewed)


@require_GET
def book_detail(request, pk):
    book = get_book_or_404(pk)
    reviews = fetch_all(
        f"SELECT r.review_id, r.rating, r.review_text, r.review_date, c.full_name AS client_name "
        f"FROM {SCHEMA_QUOTED}.review r "
        f"JOIN {SCHEMA_QUOTED}.sale_item si ON si.sale_item_id = r.sale_item_id "
        f"JOIN {SCHEMA_QUOTED}.client c ON c.client_id = r.client_id "
        "WHERE si.book_id = %s ORDER BY r.review_date DESC, r.review_id DESC LIMIT 100",
        [pk],
    )
    stats = fetch_one(
        f"SELECT COUNT(*) AS reviews_count, ROUND(AVG(r.rating)::numeric, 2) AS avg_rating "
        f"FROM {SCHEMA_QUOTED}.review r "
        f"JOIN {SCHEMA_QUOTED}.sale_item si ON si.sale_item_id = r.sale_item_id "
        "WHERE si.book_id = %s",
        [pk],
    )

    promotion = fetch_one(
        f"SELECT p.promotion_id, p.name, p.discount_percent, p.end_date "
        f"FROM {SCHEMA_QUOTED}.book_promotion bp "
        f"JOIN {SCHEMA_QUOTED}.promotion p ON p.promotion_id = bp.promotion_id "
        "WHERE bp.book_id = %s AND p.discount_percent IS NOT NULL "
        "AND (p.start_date IS NULL OR p.start_date::date <= CURRENT_DATE) "
        "AND (p.end_date IS NULL OR p.end_date::date >= CURRENT_DATE) "
        "ORDER BY p.discount_percent DESC LIMIT 1",
        [pk],
    )
    promo_book_price = None
    if promotion and book["price"] is not None:
        promo_book_price = promo_price(book["price"], promotion["discount_percent"])

    buyer_id = get_buyer_id(request)
    buyer = None
    review_state = ""
    if buyer_id:
        buyer = fetch_one(
            f"SELECT client_id, full_name FROM {SCHEMA_QUOTED}.client WHERE client_id = %s",
            [buyer_id],
        )
    if not buyer:
        review_state = "need_login"
    else:
        purchased, reviewed = buyer_purchase_status(buyer_id, pk)
        if not purchased:
            review_state = "need_purchase"
        elif reviewed:
            review_state = "already_reviewed"
        else:
            review_state = "can_review"

    return render(
        request,
        "buyer/book_detail.html",
        {
            "book": book,
            "reviews": reviews,
            "stats": stats,
            "review_state": review_state,
            "buyer": buyer,
            "promotion": promotion,
            "promo_book_price": promo_book_price,
        },
    )


@require_POST
def review_add(request, pk):
    if get_role(request) == "admin":
        return redirect("catalog:book_detail", pk=pk)

    book = get_book_or_404(pk)
    buyer_id = get_buyer_id(request)
    if not buyer_id:
        return redirect(reverse("catalog:login") + "?next=" + reverse("catalog:book_detail", args=[pk]))

    buyer = fetch_one(
        f"SELECT client_id, full_name FROM {SCHEMA_QUOTED}.client WHERE client_id = %s",
        [buyer_id],
    )
    if not buyer:
        response = redirect(reverse("catalog:login") + "?next=" + reverse("catalog:book_detail", args=[pk]))
        clear_buyer_cookie(response)
        return response

    purchased, reviewed = buyer_purchase_status(buyer_id, pk)
    if not purchased:
        messages.error(request, "Оставить отзыв можно только на купленную книгу.")
        return redirect("catalog:book_detail", pk=pk)
    if reviewed:
        messages.error(request, "Вы уже оставили отзыв на эту книгу.")
        return redirect("catalog:book_detail", pk=pk)

    rating_raw = (request.POST.get("rating") or "").strip()
    try:
        rating = int(rating_raw)
    except ValueError:
        rating = 0
    if rating < 1 or rating > 5:
        messages.error(request, "Выберите оценку от 1 до 5.")
        return redirect("catalog:book_detail", pk=pk)

    review_text = (request.POST.get("review_text") or "").strip()
    if not review_text:
        messages.error(request, "Напишите текст отзыва.")
        return redirect("catalog:book_detail", pk=pk)
    if len(review_text) > 2000:
        messages.error(request, "Текст отзыва слишком длинный: не более 2000 знаков.")
        return redirect("catalog:book_detail", pk=pk)

    purchase = fetch_one(
        f"SELECT si.sale_item_id FROM {SCHEMA_QUOTED}.sale s "
        f"JOIN {SCHEMA_QUOTED}.sale_item si ON si.sale_id = s.sale_id "
        "WHERE s.client_id = %s AND si.book_id = %s "
        "ORDER BY s.sale_date DESC, si.sale_item_id DESC LIMIT 1",
        [buyer_id, pk],
    )
    try:
        execute(
            f"INSERT INTO {SCHEMA_QUOTED}.review (client_id, sale_item_id, rating, review_text) "
            "VALUES (%s, %s, %s, %s)",
            [buyer_id, purchase["sale_item_id"], rating, review_text],
        )
        messages.success(request, "Отзыв опубликован.")
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
    return redirect(reverse("catalog:book_detail", args=[pk]) + "#reviews")
