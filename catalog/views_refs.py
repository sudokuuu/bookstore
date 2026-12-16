import psycopg2
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from catalog.auth import admin_required, get_role
from catalog.config import REF_ORDER, REFS
from catalog.db import (
    SCHEMA_QUOTED,
    execute,
    execute_returning,
    fetch_all,
    fetch_one,
    get_connection,
    human_error,
)
from catalog.forms import (
    AuthorForm,
    BookForm,
    ClientForm,
    GenreForm,
    LanguageForm,
    PromotionForm,
    PublisherForm,
    SupplierForm,
)
from catalog.services import PER_PAGE, page_number, query_without_page

FORMS = {
    "author": AuthorForm,
    "genre": GenreForm,
    "publisher": PublisherForm,
    "language": LanguageForm,
    "supplier": SupplierForm,
    "promotion": PromotionForm,
    "client": ClientForm,
    "book": BookForm,
}


def get_ref_config(table):
    config = REFS.get(table)
    if not config:
        raise Http404("Справочник не найден.")
    return config


def book_choices():
    publishers = fetch_all(
        f'SELECT publisher_id, name FROM {SCHEMA_QUOTED}.publisher ORDER BY name'
    )
    languages = fetch_all(
        f'SELECT language_id, name FROM {SCHEMA_QUOTED}.book_language ORDER BY name'
    )
    authors = fetch_all(
        f'SELECT author_id, full_name FROM {SCHEMA_QUOTED}.author ORDER BY full_name'
    )
    genres = fetch_all(
        f'SELECT genre_id, name FROM {SCHEMA_QUOTED}.genre ORDER BY name'
    )
    promotions = fetch_all(
        f'SELECT promotion_id, name FROM {SCHEMA_QUOTED}.promotion ORDER BY name'
    )
    return {
        "publishers": [(str(r["publisher_id"]), r["name"]) for r in publishers],
        "languages": [(str(r["language_id"]), r["name"]) for r in languages],
        "authors": [(str(r["author_id"]), r["full_name"]) for r in authors],
        "genres": [(str(r["genre_id"]), r["name"]) for r in genres],
        "promotions": [(str(r["promotion_id"]), r["name"]) for r in promotions],
    }


@admin_required
@require_GET
def refs_hub(request):
    cards = []
    for key in REF_ORDER:
        config = REFS[key]
        cards.append({"key": key, **config})
    return render(request, "refs/hub.html", {"cards": cards})


@require_GET
def ref_list(request, table):
    config = get_ref_config(table)
    role = get_role(request)
    query = (request.GET.get("q") or "").strip()
    page = page_number(request)

    if role != "admin":
        if table == "book":
            return user_catalog(request, query, page)
        return render(
            request,
            "403.html",
            {"message": "Раздел доступен только в режиме администратора."},
            status=403,
        )

    columns = config["columns_all"] if role == "admin" else config["columns_user"]

    if table == "book":
        return list_books(request, config, columns, query, page)

    table_sql = f"{SCHEMA_QUOTED}.{config['table']}"
    where = ""
    params = []
    if query:
        conditions = []
        for column in config["search_columns"]:
            conditions.append(f"{column} ILIKE %s")
            params.append(f"%{query}%")
        conditions.append(f"CAST({config['pk']} AS TEXT) = %s")
        params.append(query)
        where = " WHERE (" + " OR ".join(conditions) + ")"

    total = fetch_one(f"SELECT COUNT(*) AS cnt FROM {table_sql}{where}", params)["cnt"]
    offset = (page - 1) * PER_PAGE
    rows = fetch_all(
        f"SELECT * FROM {table_sql}{where} ORDER BY {config['order']} LIMIT %s OFFSET %s",
        params + [PER_PAGE, offset],
    )

    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)

    context = {
        "config": config,
        "table": table,
        "columns": columns,
        "rows": rows,
        "query": query,
        "total": total,
        "page": page,
        "pages": pages,
        "pages_range": range(1, pages + 1),
        "qs": query_without_page(request),
        "can_edit": role == "admin",
    }
    return render(request, "refs/list.html", context)


def user_catalog(request, query, page):
    where = ""
    params = []
    if query:
        where = " WHERE (b.title ILIKE %s OR CAST(b.book_id AS TEXT) = %s)"
        params = [f"%{query}%", query]
    from_clause = (
        f"FROM {SCHEMA_QUOTED}.book b "
        f"LEFT JOIN {SCHEMA_QUOTED}.publisher p ON p.publisher_id = b.publisher_id"
    )
    total = fetch_one(f"SELECT COUNT(*) AS cnt {from_clause}{where}", params)["cnt"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE
    rows = fetch_all(
        f"SELECT b.book_id, b.title, p.name AS publisher_name, b.price, b.publication_year, "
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
        params + [PER_PAGE, offset],
    )
    columns = [
        ("book_id", "Код"),
        ("title", "Название"),
        ("authors", "Авторы"),
        ("genres", "Жанры"),
        ("publisher_name", "Издательство"),
        ("price", "Цена, ₽"),
        ("publication_year", "Год издания"),
        ("availability", "Наличие"),
    ]
    return render(
        request,
        "buyer/catalog.html",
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


def list_books(request, config, columns, query, page):
    from_clause = (
        f'FROM {SCHEMA_QUOTED}.book b '
        f'LEFT JOIN {SCHEMA_QUOTED}.publisher p ON p.publisher_id = b.publisher_id '
        f'LEFT JOIN {SCHEMA_QUOTED}.book_language l ON l.language_id = b.language_id'
    )
    where = ""
    params = []
    if query:
        where = " WHERE (b.title ILIKE %s OR CAST(b.book_id AS TEXT) = %s)"
        params = [f"%{query}%", query]

    total = fetch_one(f"SELECT COUNT(*) AS cnt {from_clause}{where}", params)["cnt"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)
    offset = (page - 1) * PER_PAGE
    rows = fetch_all(
        f"SELECT b.book_id, b.title, p.name AS publisher_name, l.name AS language_name, "
        f"b.price, b.publication_year, b.page_count, b.stock_quantity, "
        f"CASE WHEN COALESCE(b.stock_quantity, 0) > 0 THEN 'В наличии' ELSE 'Нет в наличии' END AS availability "
        f"{from_clause}{where} ORDER BY b.book_id LIMIT %s OFFSET %s",
        params + [PER_PAGE, offset],
    )
    role = get_role(request)
    return render(
        request,
        "refs/list.html",
        {
            "config": config,
            "table": "book",
            "columns": columns,
            "rows": rows,
            "query": query,
            "total": total,
            "page": page,
            "pages": pages,
            "pages_range": range(1, pages + 1),
            "qs": query_without_page(request),
            "can_edit": role == "admin",
        },
    )


def form_initial_from_row(table, row):
    config = REFS[table]
    initial = {}
    for field in config["update_fields"]:
        value = row.get(field)
        if isinstance(value, str) and value and value[0].isdigit() and "T00:" in value:
            value = value[:10]
        initial[field] = value
    if table == "book":
        initial["publisher_id"] = str(row["publisher_id"]) if row.get("publisher_id") else ""
        initial["language_id"] = str(row["language_id"]) if row.get("language_id") else ""
        authors = fetch_all(
            f'SELECT author_id FROM {SCHEMA_QUOTED}.book_author WHERE book_id = %s',
            [row["book_id"]],
        )
        genres = fetch_all(
            f'SELECT genre_id FROM {SCHEMA_QUOTED}.book_genre WHERE book_id = %s',
            [row["book_id"]],
        )
        promotions = fetch_all(
            f'SELECT promotion_id FROM {SCHEMA_QUOTED}.book_promotion WHERE book_id = %s',
            [row["book_id"]],
        )
        initial["authors"] = [str(r["author_id"]) for r in authors]
        initial["genres"] = [str(r["genre_id"]) for r in genres]
        initial["promotions"] = [str(r["promotion_id"]) for r in promotions]
    return initial


def save_book(request, form, book_id=None):
    data = form.cleaned_data
    publisher_id = int(data["publisher_id"]) if data.get("publisher_id") else None
    language_id = int(data["language_id"]) if data.get("language_id") else None
    authors = [int(x) for x in data.get("authors") or []]
    genres = [int(x) for x in data.get("genres") or []]
    promotions = [int(x) for x in data.get("promotions") or []]

    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                if book_id is None:
                    cur.execute(
                        f"INSERT INTO {SCHEMA_QUOTED}.book "
                        "(publisher_id, language_id, title, price, publication_year, page_count, stock_quantity) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING book_id",
                        (
                            publisher_id,
                            language_id,
                            data["title"],
                            data["price"],
                            data.get("publication_year"),
                            data.get("page_count"),
                            data.get("stock_quantity") or 0,
                        ),
                    )
                    book_id = cur.fetchone()[0]
                else:
                    cur.execute(
                        f"UPDATE {SCHEMA_QUOTED}.book SET publisher_id=%s, language_id=%s, title=%s, "
                        "price=%s, publication_year=%s, page_count=%s, stock_quantity=%s WHERE book_id=%s",
                        (
                            publisher_id,
                            language_id,
                            data["title"],
                            data["price"],
                            data.get("publication_year"),
                            data.get("page_count"),
                            data.get("stock_quantity") or 0,
                            book_id,
                        ),
                    )
                    cur.execute(
                        f'DELETE FROM {SCHEMA_QUOTED}.book_author WHERE book_id = %s', [book_id]
                    )
                    cur.execute(
                        f'DELETE FROM {SCHEMA_QUOTED}.book_genre WHERE book_id = %s', [book_id]
                    )
                    cur.execute(
                        f'DELETE FROM {SCHEMA_QUOTED}.book_promotion WHERE book_id = %s', [book_id]
                    )
                for author_id in authors:
                    cur.execute(
                        f'INSERT INTO {SCHEMA_QUOTED}.book_author (book_id, author_id) VALUES (%s, %s)',
                        [book_id, author_id],
                    )
                for genre_id in genres:
                    cur.execute(
                        f'INSERT INTO {SCHEMA_QUOTED}.book_genre (book_id, genre_id) VALUES (%s, %s)',
                        [book_id, genre_id],
                    )
                for promotion_id in promotions:
                    cur.execute(
                        f'INSERT INTO {SCHEMA_QUOTED}.book_promotion (promotion_id, book_id) VALUES (%s, %s)',
                        [promotion_id, book_id],
                    )
        return book_id
    finally:
        conn.close()


@admin_required
@require_http_methods(["GET", "POST"])
def ref_add(request, table):
    config = get_ref_config(table)
    if table == "book":
        choices = book_choices()
        form = BookForm(request.POST or None, choices=choices)
    else:
        form = FORMS[config["form"]](request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            if table == "book":
                new_id = save_book(request, form)
                messages.success(request, f"Книга добавлена. Код записи: {new_id}.")
            else:
                fields = config["insert_fields"]
                columns = ", ".join(fields)
                placeholders = ", ".join(["%s"] * len(fields))
                values = [form.cleaned_data.get(field) for field in fields]
                new_id = execute_returning(
                    f"INSERT INTO {SCHEMA_QUOTED}.{config['table']} ({columns}) "
                    f"VALUES ({placeholders}) RETURNING {config['pk']}",
                    values,
                )
                messages.success(request, f"Запись добавлена. Код записи: {new_id}.")
            return redirect("catalog:ref_list", table=table)
        except psycopg2.Error as exc:
            messages.error(request, human_error(exc))

    return render(
        request,
        "refs/form.html",
        {"config": config, "form": form, "table": table, "is_edit": False},
    )


@admin_required
@require_http_methods(["GET", "POST"])
def ref_edit(request, table, pk):
    config = get_ref_config(table)
    row = fetch_one(
        f"SELECT * FROM {SCHEMA_QUOTED}.{config['table']} WHERE {config['pk']} = %s",
        [pk],
    )
    if not row:
        raise Http404("Запись не найдена.")

    initial = form_initial_from_row(table, row)
    if table == "book":
        choices = book_choices()
        form = BookForm(request.POST or None, choices=choices, initial=initial)
    else:
        form = FORMS[config["form"]](request.POST or None, initial=initial)

    if request.method == "POST" and form.is_valid():
        try:
            if table == "book":
                save_book(request, form, book_id=pk)
                messages.success(request, "Изменения сохранены.")
            else:
                fields = config["update_fields"]
                assignments = ", ".join(f"{field} = %s" for field in fields)
                values = [form.cleaned_data.get(field) for field in fields] + [pk]
                execute(
                    f"UPDATE {SCHEMA_QUOTED}.{config['table']} SET {assignments} "
                    f"WHERE {config['pk']} = %s",
                    values,
                )
                messages.success(request, "Изменения сохранены.")
            return redirect("catalog:ref_list", table=table)
        except psycopg2.Error as exc:
            messages.error(request, human_error(exc))

    return render(
        request,
        "refs/form.html",
        {"config": config, "form": form, "table": table, "is_edit": True, "object_id": pk},
    )


@admin_required
@require_http_methods(["GET", "POST"])
def ref_delete(request, table, pk):
    config = get_ref_config(table)
    row = fetch_one(
        f"SELECT * FROM {SCHEMA_QUOTED}.{config['table']} WHERE {config['pk']} = %s",
        [pk],
    )
    if not row:
        raise Http404("Запись не найдена.")

    if request.method == "POST":
        try:
            execute(
                f"DELETE FROM {SCHEMA_QUOTED}.{config['table']} WHERE {config['pk']} = %s",
                [pk],
            )
            messages.success(request, "Запись удалена.")
            return redirect("catalog:ref_list", table=table)
        except psycopg2.Error as exc:
            messages.error(request, human_error(exc))
            return redirect("catalog:ref_list", table=table)

    name_field = None
    for candidate in ("full_name", "name", "title"):
        if candidate in row:
            name_field = candidate
            break
    object_name = str(row.get(name_field)) if name_field else str(pk)
    return render(
        request,
        "confirm_delete.html",
        {
            "title": "Удаление записи",
            "message": f"Удалить запись «{object_name}» из раздела «{config['title']}»?",
            "cancel_url": f"/refs/{table}/",
        },
    )
