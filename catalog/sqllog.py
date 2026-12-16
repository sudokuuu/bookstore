from collections import deque
from datetime import datetime
from threading import Lock

_MAX_ENTRIES = 300
_LOG = deque(maxlen=_MAX_ENTRIES)
_LOCK = Lock()

ACTION_LABELS = {
    "SELECT": "Чтение",
    "INSERT": "Добавление",
    "UPDATE": "Изменение",
    "DELETE": "Удаление",
    "REFRESH": "Обновление",
    "WITH": "Запрос",
}


def _detect_action(sql_text):
    for word in "".join(ch if (ch.isalpha() or ch == " ") else " " for ch in sql_text[:120]).split():
        upper = word.upper()
        if upper in ACTION_LABELS:
            return upper
    return ""


def log_query(sql, params=None, error=False):
    text = " ".join(str(sql).split())
    action = _detect_action(text)
    params_text = ""
    if params is not None:
        try:
            values = list(params) if isinstance(params, (list, tuple)) else [params]
            parts = []
            for value in values:
                rendered = str(value)
                if len(rendered) > 150:
                    rendered = rendered[:147] + "..."
                parts.append(rendered)
            params_text = " | ".join(parts)
        except Exception:
            params_text = str(params)[:300]
    entry = {
        "time": datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
        "sql": text,
        "params": params_text,
        "action": action or "QUERY",
        "action_label": ACTION_LABELS.get(action, "Запрос"),
        "error": bool(error),
    }
    with _LOCK:
        _LOG.append(entry)


def get_log():
    with _LOCK:
        return list(reversed(list(_LOG)))


def clear_log():
    with _LOCK:
        _LOG.clear()
