from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from catalog.auth import admin_required
from catalog.sqllog import clear_log, get_log


@admin_required
@require_GET
def sql_log(request):
    entries = get_log()
    only_modify = request.GET.get("only") == "modify"
    if only_modify:
        entries = [
            entry
            for entry in entries
            if entry["action"] in ("INSERT", "UPDATE", "DELETE", "REFRESH")
        ]
    return render(
        request,
        "sqllog/index.html",
        {"entries": entries, "only_modify": only_modify},
    )


@admin_required
@require_POST
def sql_log_clear(request):
    clear_log()
    messages.success(request, "Журнал запросов очищен.")
    return redirect("catalog:sql_log")
