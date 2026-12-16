from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from catalog.auth import (
    authenticate_user,
    clear_buyer_cookie,
    clear_role_cookie,
    get_buyer_id,
    get_role,
    set_buyer_cookie,
    set_role_cookie,
)
from catalog.buyer_auth import verify_buyer_password
from catalog.forms import BuyerLoginForm
from catalog.services import find_client_by_login


def safe_next_url(value):
    if value and value.startswith("/") and not value.startswith("//"):
        return value
    return ""


@require_http_methods(["GET", "POST"])
def login_view(request):
    if get_role(request):
        return redirect("catalog:home")

    next_url = safe_next_url(request.GET.get("next") or request.POST.get("next") or "")

    if request.method == "GET" and get_buyer_id(request):
        return redirect(next_url or "catalog:home")

    buyer_form = BuyerLoginForm()
    error_buyer = None
    error_admin = None
    login_value = ""
    form_type = request.POST.get("form_type") if request.method == "POST" else ""

    if request.method == "POST":
        if form_type == "buyer":
            buyer_form = BuyerLoginForm(request.POST)
            if buyer_form.is_valid():
                data = buyer_form.cleaned_data
                client = find_client_by_login(data["login"])
                if not client or not verify_buyer_password(client["client_id"], data["password"]):
                    error_buyer = "Неверная электронная почта, телефон или пароль."
                else:
                    response = redirect(next_url or "catalog:buyer_account")
                    set_buyer_cookie(response, client["client_id"])
                    messages.success(request, "Вы вошли как покупатель.")
                    return response
        else:
            login_value = (request.POST.get("login") or "").strip()
            password = request.POST.get("password") or ""
            role = authenticate_user(login_value, password)
            if role is None:
                error_admin = "Неверное имя пользователя или пароль."
            else:
                response = redirect(next_url or "catalog:home")
                set_role_cookie(response, role)
                messages.success(request, "Вы вошли в режим «Администратор».")
                return response

    return render(
        request,
        "login.html",
        {
            "buyer_form": buyer_form,
            "error_buyer": error_buyer,
            "error_admin": error_admin,
            "login_value": login_value,
            "next": next_url,
        },
    )


@require_GET
def logout_view(request):
    response = redirect("catalog:home")
    clear_role_cookie(response)
    clear_buyer_cookie(response)
    return response


@require_GET
def home(request):
    return render(request, "home.html")
