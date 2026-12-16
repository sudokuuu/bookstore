import hmac
from functools import wraps

from django.conf import settings
from django.core import signing
from django.shortcuts import redirect, render

ROLE_COOKIE = "ui_role"
ROLE_SALT = "bookstore.role"
ROLE_TITLES = {
    "admin": "Администратор",
}
BUYER_COOKIE = "buyer_client"
BUYER_SALT = "bookstore.buyer"


def get_role(request):
    try:
        role = request.get_signed_cookie(
            ROLE_COOKIE, default=None, salt=ROLE_SALT, max_age=12 * 60 * 60
        )
    except signing.BadSignature:
        return None
    if role not in ROLE_TITLES:
        return None
    return role


def set_role_cookie(response, role):
    response.set_signed_cookie(
        ROLE_COOKIE,
        role,
        salt=ROLE_SALT,
        max_age=12 * 60 * 60,
        httponly=True,
        samesite="Lax",
    )
    return response


def clear_role_cookie(response):
    response.delete_cookie(ROLE_COOKIE)
    return response


def get_buyer_id(request):
    try:
        raw = request.get_signed_cookie(
            BUYER_COOKIE, default=None, salt=BUYER_SALT, max_age=12 * 60 * 60
        )
    except signing.BadSignature:
        return None
    if not raw:
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def set_buyer_cookie(response, client_id):
    response.set_signed_cookie(
        BUYER_COOKIE,
        str(client_id),
        salt=BUYER_SALT,
        max_age=12 * 60 * 60,
        httponly=True,
        samesite="Lax",
    )
    return response


def clear_buyer_cookie(response):
    response.delete_cookie(BUYER_COOKIE)
    return response


def authenticate_user(login, password):
    candidates = (
        (settings.ADMIN_LOGIN, settings.ADMIN_PASSWORD, "admin"),
    )
    for expected_login, expected_password, role in candidates:
        login_ok = hmac.compare_digest(str(login).encode("utf-8"), str(expected_login).encode("utf-8"))
        password_ok = hmac.compare_digest(str(password).encode("utf-8"), str(expected_password).encode("utf-8"))
        if login_ok and password_ok:
            return role
    return None


def login_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        role = get_role(request)
        if role is None:
            return redirect(settings.LOGIN_URL)
        request.role = role
        return view(request, *args, **kwargs)

    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        role = get_role(request)
        if role is None:
            return redirect(settings.LOGIN_URL)
        request.role = role
        if role != "admin":
            return render(
                request,
                "403.html",
                {"message": "Действие доступно только в режиме администратора."},
                status=403,
            )
        return view(request, *args, **kwargs)

    return wrapper
