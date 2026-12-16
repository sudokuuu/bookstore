import sqlite3
from pathlib import Path

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password


def _connect():
    path = Path(settings.BUYER_AUTH_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.execute(
        "CREATE TABLE IF NOT EXISTS buyer_passwords ("
        "client_id INTEGER PRIMARY KEY, password_hash TEXT NOT NULL)"
    )
    return conn


def set_buyer_password(client_id, raw_password):
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO buyer_passwords (client_id, password_hash) VALUES (?, ?) "
                "ON CONFLICT(client_id) DO UPDATE SET password_hash = excluded.password_hash",
                (int(client_id), make_password(raw_password)),
            )
    finally:
        conn.close()


def verify_buyer_password(client_id, raw_password):
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT password_hash FROM buyer_passwords WHERE client_id = ?",
            (int(client_id),),
        ).fetchone()
        if not row:
            return False
        return check_password(raw_password, row[0])
    finally:
        conn.close()
