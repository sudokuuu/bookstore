import psycopg2
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from catalog.auth import admin_required
from catalog.db import SCHEMA_QUOTED, fetch_all, get_connection, human_error

ATTACK_COOKIE = "attack_protection"
ATTACK_SALT = "bookstore.attack"

ATTACK_EXAMPLE = (
    "' AND 1=0 UNION SELECT client_id, full_name, personal_discount_percent::numeric "
    'FROM "Книжный магазин".client WHERE client_id <= 5 -- '
)


def protection_enabled(request):
    try:
        value = request.get_signed_cookie(
            ATTACK_COOKIE, default="0", salt=ATTACK_SALT, max_age=24 * 60 * 60
        )
    except Exception:
        return False
    return value == "1"


@admin_required
@require_GET
def attack_demo(request):
    protected = protection_enabled(request)
    query = request.GET.get("q") or ""
    submitted = "q" in request.GET
    rows = []
    error = None

    if submitted:
        if protected:
            sql = (
                f"SELECT b.book_id, b.title, b.price FROM {SCHEMA_QUOTED}.book b "
                "WHERE b.title ILIKE %s ORDER BY b.book_id LIMIT 20"
            )
            try:
                data = fetch_all(sql, [f"%{query}%"])
                rows = [
                    {"c1": row["book_id"], "c2": row["title"], "c3": row["price"]}
                    for row in data
                ]
            except psycopg2.Error as exc:
                error = human_error(exc)
        else:
            # Намеренно уязвимый запрос: значение подставляется в текст запроса склейкой строк.
            sql = (
                f"SELECT b.book_id, b.title, b.price FROM {SCHEMA_QUOTED}.book b "
                f"WHERE b.title ILIKE '%{query}%' ORDER BY b.book_id"
            )
            conn = None
            try:
                conn = get_connection(readonly=True)
                with conn.cursor() as cur:
                    cur.execute(sql)
                    data = cur.fetchmany(20)
                rows = [{"c1": row[0], "c2": row[1], "c3": row[2]} for row in data]
            except psycopg2.Error as exc:
                error = human_error(exc)
            finally:
                if conn is not None:
                    conn.close()

    return render(
        request,
        "security/attack_demo.html",
        {
            "protected": protected,
            "query": query,
            "submitted": submitted,
            "rows": rows,
            "error": error,
            "attack_example": ATTACK_EXAMPLE,
        },
    )


@admin_required
@require_POST
def attack_demo_toggle(request):
    current = protection_enabled(request)
    new_value = "0" if current else "1"
    response = redirect("catalog:attack_demo")
    response.set_signed_cookie(
        ATTACK_COOKIE,
        new_value,
        salt=ATTACK_SALT,
        max_age=24 * 60 * 60,
        httponly=True,
        samesite="Lax",
    )
    if new_value == "1":
        messages.success(request, "Защита включена: запросы выполняются с параметрами.")
    else:
        messages.warning(request, "Защита выключена: поиск снова уязвим для внедрения.")
    return response
