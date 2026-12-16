import psycopg2
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from catalog.auth import admin_required, get_role
from catalog.config import VIEW_REPORTS
from catalog.db import SCHEMA_QUOTED, execute, fetch_all, fetch_one, human_error
from catalog.forms import BookGenreEditForm, BookGenreForm, ClientViewForm
from catalog.services import PER_PAGE, page_number, query_without_page


@admin_required
@require_GET
def views_hub(request):
    return render(request, "presentations/hub.html", {"views": VIEW_REPORTS})


@admin_required
@require_GET
def view_books(request):
    query = (request.GET.get("q") or "").strip()
    page = page_number(request)
    where = ""
    params = []
    if query:
        where = " WHERE title ILIKE %s"
        params = [f"%{query}%"]
    from_clause = f'FROM {SCHEMA_QUOTED}."view_book_details"'
    total = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM (SELECT DISTINCT book_id, title, author_name, genre_name "
        f"{from_clause}{where}) AS t",
        params,
    )["cnt"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE
    rows = fetch_all(
        f"SELECT DISTINCT book_id, title, author_name, genre_name, price, publication_year "
        f"{from_clause}{where} ORDER BY book_id, author_name, genre_name LIMIT %s OFFSET %s",
        params + [PER_PAGE, offset],
    )
    columns = [
        ("book_id", "Код книги"),
        ("title", "Название"),
        ("author_name", "Автор"),
        ("genre_name", "Жанр"),
        ("price", "Цена, ₽"),
        ("publication_year", "Год издания"),
    ]
    return render(
        request,
        "presentations/view_books.html",
        {
            "rows": rows,
            "columns": columns,
            "query": query,
            "total": total,
            "page": page,
            "pages": pages,
            "pages_range": range(1, pages + 1),
            "qs": query_without_page(request),
        },
    )


@admin_required
@require_GET
def view_publishers(request):
    query = (request.GET.get("q") or "").strip()
    page = page_number(request)
    where = ""
    params = []
    if query:
        where = " WHERE publisher_name ILIKE %s"
        params = [f"%{query}%"]
    from_clause = f'FROM {SCHEMA_QUOTED}."view_publisher_stats"'
    total = fetch_one(f"SELECT COUNT(*) AS cnt {from_clause}{where}", params)["cnt"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE
    rows = fetch_all(
        f"SELECT publisher_name, books_count, avg_price {from_clause}{where} "
        f"ORDER BY books_count DESC, publisher_name LIMIT %s OFFSET %s",
        params + [PER_PAGE, offset],
    )
    columns = [
        ("publisher_name", "Издательство"),
        ("books_count", "Количество книг"),
        ("avg_price", "Средняя цена, ₽"),
    ]
    return render(
        request,
        "presentations/view_publishers.html",
        {
            "rows": rows,
            "columns": columns,
            "query": query,
            "total": total,
            "page": page,
            "pages": pages,
            "pages_range": range(1, pages + 1),
            "qs": query_without_page(request),
        },
    )


@admin_required
@require_GET
def view_active_clients(request):
    query = (request.GET.get("q") or "").strip()
    page = page_number(request)
    role = get_role(request)
    where = ""
    params = []
    if query:
        where = " WHERE full_name ILIKE %s"
        params = [f"%{query}%"]
    from_clause = f'FROM {SCHEMA_QUOTED}."view_active_clients"'
    total = fetch_one(f"SELECT COUNT(*) AS cnt {from_clause}{where}", params)["cnt"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE
    rows = fetch_all(
        f"SELECT client_id, full_name, email, phone {from_clause}{where} "
        f"ORDER BY client_id LIMIT %s OFFSET %s",
        params + [PER_PAGE, offset],
    )
    if role == "admin":
        columns = [
            ("client_id", "Код"),
            ("full_name", "Полное имя"),
            ("email", "Электронная почта"),
            ("phone", "Телефон"),
        ]
    else:
        columns = [
            ("client_id", "Код"),
            ("full_name", "Полное имя"),
            ("phone", "Телефон"),
        ]
    return render(
        request,
        "presentations/view_clients.html",
        {
            "rows": rows,
            "columns": columns,
            "query": query,
            "total": total,
            "page": page,
            "pages": pages,
            "pages_range": range(1, pages + 1),
            "qs": query_without_page(request),
        },
    )


@admin_required
@require_GET
def view_input_hub(request):
    return render(request, "view_input/hub.html")


@admin_required
@require_http_methods(["GET", "POST"])
def clients_local(request):
    return client_view_page(
        request,
        view_name="view_clients_local",
        page_title="Клиенты через представление с локальной проверкой",
        description=(
            "Данные вводятся в представление, которое показывает клиентов со скидкой не меньше 10 процентов. "
            "При вставке проверяется только условие самого представления: скидка должна быть не меньше 10 процентов."
        ),
        extra_css_class="local",
        is_admin_page=True,
    )


@admin_required
@require_http_methods(["GET", "POST"])
def clients_cascaded(request):
    return client_view_page(
        request,
        view_name="view_clients_cascaded",
        page_title="Клиенты через представление с каскадной проверкой",
        description=(
            "Данные вводятся в представление, которое показывает клиентов со скидкой не меньше 10 процентов. "
            "При вставке проверяются условия самого представления и базового представления: скидка должна быть не меньше 10 процентов."
        ),
        extra_css_class="cascaded",
        is_admin_page=False,
    )


def client_view_page(request, view_name, page_title, description, extra_css_class, is_admin_page):
    form = ClientViewForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            execute(
                f'INSERT INTO {SCHEMA_QUOTED}."{view_name}" '
                "(full_name, email, personal_discount_percent) VALUES (%s, %s, %s)",
                [data["full_name"], data.get("email") or None, data["personal_discount_percent"]],
            )
            messages.success(request, "Клиент добавлен через представление.")
            return redirect(request.path + "?added=1")
        except psycopg2.Error as exc:
            messages.error(request, human_error(exc))
            return redirect(request.path)

    query = (request.GET.get("q") or "").strip()
    page = page_number(request)
    where = ""
    params = []
    if query:
        where = " WHERE full_name ILIKE %s"
        params = [f"%{query}%"]
    from_clause = f'FROM {SCHEMA_QUOTED}."{view_name}"'
    total = fetch_one(f"SELECT COUNT(*) AS cnt {from_clause}{where}", params)["cnt"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE
    rows = fetch_all(
        f"SELECT client_id, full_name, email, personal_discount_percent {from_clause}{where} "
        f"ORDER BY client_id LIMIT %s OFFSET %s",
        params + [PER_PAGE, offset],
    )
    role = get_role(request)
    if role == "admin":
        columns = [
            ("client_id", "Код"),
            ("full_name", "Полное имя"),
            ("email", "Электронная почта"),
            ("personal_discount_percent", "Скидка, %"),
        ]
    else:
        columns = [
            ("client_id", "Код"),
            ("full_name", "Полное имя"),
            ("personal_discount_percent", "Скидка, %"),
        ]
    return render(
        request,
        "view_input/clients.html",
        {
            "form": form if request.method == "POST" else ClientViewForm(),
            "rows": rows,
            "columns": columns,
            "query": query,
            "total": total,
            "page": page,
            "pages": pages,
            "pages_range": range(1, pages + 1),
            "qs": query_without_page(request),
            "page_title": page_title,
            "description": description,
            "view_class": extra_css_class,
            "is_admin_page": is_admin_page,
        },
    )


@admin_required
@require_http_methods(["GET", "POST"])
def books_genres(request):
    form = BookGenreForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            execute(
                f'INSERT INTO {SCHEMA_QUOTED}."view_books_genres" '
                "(title, genre_name, price, publication_year) VALUES (%s, %s, %s, %s)",
                [data["title"], data["genre_name"], data["price"], data.get("publication_year")],
            )
            messages.success(
                request,
                "Книга добавлена через представление. Обратите внимание: остаток на складе у новой книги пустой.",
            )
            return redirect("catalog:view_books_genres")
        except psycopg2.Error as exc:
            messages.error(request, human_error(exc))

    query = (request.GET.get("q") or "").strip()
    page = page_number(request)
    where = ""
    params = []
    if query:
        where = " WHERE title ILIKE %s OR CAST(book_id AS TEXT) = %s"
        params = [f"%{query}%", query]
    from_clause = f'FROM {SCHEMA_QUOTED}."view_books_genres"'
    total = fetch_one(f"SELECT COUNT(*) AS cnt {from_clause}{where}", params)["cnt"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE
    rows = fetch_all(
        f"SELECT book_id, title, genre_name, price, publication_year {from_clause}{where} "
        f"ORDER BY book_id LIMIT %s OFFSET %s",
        params + [PER_PAGE, offset],
    )
    return render(
        request,
        "view_input/books_genres.html",
        {
            "form": form if request.method == "POST" else BookGenreForm(),
            "rows": rows,
            "query": query,
            "total": total,
            "page": page,
            "pages": pages,
            "pages_range": range(1, pages + 1),
            "qs": query_without_page(request),
        },
    )


@admin_required
@require_http_methods(["GET", "POST"])
def books_genres_edit(request, pk):
    row = fetch_one(
        f'SELECT book_id, title, genre_name, price, publication_year '
        f'FROM {SCHEMA_QUOTED}."view_books_genres" WHERE book_id = %s',
        [pk],
    )
    if not row:
        raise Http404("Запись не найдена.")

    form = BookGenreEditForm(
        request.POST or None,
        initial={"title": row["title"], "genre_name": row["genre_name"]},
    )
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            execute(
                f'UPDATE {SCHEMA_QUOTED}."view_books_genres" SET title = %s, genre_name = %s WHERE book_id = %s',
                [data["title"], data["genre_name"], pk],
            )
            messages.success(request, "Название книги и жанр обновлены через представление.")
            return redirect("catalog:view_books_genres")
        except psycopg2.Error as exc:
            messages.error(request, human_error(exc))

    return render(
        request,
        "view_input/books_genres_edit.html",
        {"form": form, "row": row, "book_id": pk},
    )


@admin_required
@require_POST
def books_genres_delete(request, pk):
    try:
        execute(
            f'DELETE FROM {SCHEMA_QUOTED}."view_books_genres" WHERE book_id = %s',
            [pk],
        )
        messages.success(request, "Запись удалена через представление.")
    except psycopg2.Error as exc:
        messages.error(request, human_error(exc))
    return redirect("catalog:view_books_genres")
