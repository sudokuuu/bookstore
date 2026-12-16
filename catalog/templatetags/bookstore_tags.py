from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def ru_date(value):
    if value in (None, ""):
        return "—"
    if isinstance(value, datetime):
        return value.strftime("%d.%m.%Y")
    if isinstance(value, date):
        return value.strftime("%d.%m.%Y")
    return str(value)


@register.filter
def ru_money(value):
    if value in (None, ""):
        return "—"
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return str(value)
    formatted = f"{number:,.2f}".replace(",", " ").replace(".", ",")
    return f"{formatted} ₽"


@register.filter
def ru_number(value):
    if value in (None, ""):
        return "—"
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return str(value)
    if number == number.to_integral_value():
        return f"{int(number):,}".replace(",", " ")
    return f"{number:,.2f}".replace(",", " ").replace(".", ",")


@register.filter
def ru_value(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "Да" if value else "Нет"
    if isinstance(value, (datetime, date)):
        return ru_date(value)
    return value


@register.filter
def is_date_field(value):
    return isinstance(value, (datetime, date))


@register.filter
def get_item(mapping, key):
    if isinstance(mapping, dict):
        return mapping.get(key)
    try:
        return mapping[key]
    except (KeyError, IndexError, TypeError):
        return None
