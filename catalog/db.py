import psycopg2
import psycopg2.extras
from django.conf import settings

from catalog.sqllog import log_query

SCHEMA_QUOTED = '"Книжный магазин"'


class LoggingCursor(psycopg2.extensions.cursor):
    def execute(self, query, vars=None):
        try:
            result = super().execute(query, vars)
        except Exception:
            log_query(query, vars, error=True)
            raise
        log_query(query, vars)
        return result


class LoggingDictCursor(psycopg2.extras.RealDictCursor):
    def execute(self, query, vars=None):
        try:
            result = super().execute(query, vars)
        except Exception:
            log_query(query, vars, error=True)
            raise
        log_query(query, vars)
        return result

IDENTIFIER_REPLACEMENTS = {
    "view_clients_local": "представления с локальной проверкой",
    "view_clients_cascaded": "представления с каскадной проверкой",
    "view_clients_base": "базового представления",
    "view_book_details": "представления о книгах",
    "view_books_genres": "представления книг с жанрами",
    "view_publisher_stats": "представления статистики издательств",
    "view_active_clients": "представления активных клиентов",
    "mv_client_orders": "материализованного представления",
    "personal_discount_percent": "персональная скидка",
    "stock_quantity": "остаток на складе",
    "book_id": "код книги",
    "client_id": "код клиента",
    "sale_id": "код продажи",
    "sale_item": "позиция продажи",
    "supply_item": "позиция поставки",
    "book_genre": "связь книги и жанра",
    "book_author": "связь книги и автора",
    "book_promotion": "связь книги и акции",
}


def get_connection(readonly=False, autocommit=False):
    conn = psycopg2.connect(
        host=settings.POSTGRES_HOST,
        port=settings.POSTGRES_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.POSTGRES_USER,
        password=settings.POSTGRES_PASSWORD,
    )
    if readonly:
        conn.set_session(readonly=True, autocommit=True)
    else:
        conn.autocommit = autocommit
    conn.cursor_factory = LoggingCursor
    return conn


def fetch_all(sql, params=None):
    conn = get_connection(autocommit=True)
    try:
        with conn.cursor(cursor_factory=LoggingDictCursor) as cur:
            cur.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def fetch_one(sql, params=None):
    conn = get_connection(autocommit=True)
    try:
        with conn.cursor(cursor_factory=LoggingDictCursor) as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
            return dict(row) if row else None
    finally:
        conn.close()


def execute(sql, params=None):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.rowcount
    finally:
        conn.close()


def execute_returning(sql, params=None):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
                return row[0] if row else None
    finally:
        conn.close()


def execute_many_in_transaction(statements):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                result = None
                for sql, params in statements:
                    cur.execute(sql, params)
                    if cur.description:
                        row = cur.fetchone()
                        result = row[0] if row and len(row) == 1 else row
                return result
    finally:
        conn.close()


def human_error(exc):
    diag = getattr(exc, "diag", None)
    primary = getattr(diag, "message_primary", None)
    if primary:
        text = primary.strip()
    else:
        lines = [line.strip() for line in str(exc).splitlines() if line.strip()]
        text = lines[0] if lines else "Операция отклонена базой данных."
        text = text.replace("ОШИБКА:", "").strip()

    if "ограничение-проверку для представления" in text:
        if "view_clients_cascaded" in text:
            return (
                "Значение не прошло проверку представления: скидка должна быть "
                "не меньше 10 процентов (каскадная проверка условия)."
            )
        if "view_clients_local" in text:
            return (
                "Значение не прошло проверку представления: скидка должна быть "
                "не меньше 10 процентов."
            )
        return "Значение не прошло проверку представления."

    for source, replacement in IDENTIFIER_REPLACEMENTS.items():
        text = text.replace(source, replacement)

    text = text.replace('"', "").replace("схема ", "").strip()
    if not text.lower().startswith("ошибка"):
        text = "Ошибка базы данных: " + text
    return text
