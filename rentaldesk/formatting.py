"""Форматування дат, сум і кількостей мовою інтерфейсу."""
import math
from datetime import date, datetime

from .i18n import current_language, gettext as _, ngettext


SLASH_DATES = ("en", "es", "fr")  # 24/12/2026 замість 24.12.2026


def days(number):
    return ngettext("день|дні|днів", number)


def date_format():
    return "%d/%m/%Y" if current_language() in SLASH_DATES else "%d.%m.%Y"


def localdate(value):
    try:
        return date.fromisoformat(str(value)).strftime(date_format())
    except ValueError:
        return value or "—"


def decimal(text):
    return text if current_language() == "en" else text.replace(",", "\u00a0").replace(".", ",")


def uadate(value):
    """Дата для договору — завжди українською, незалежно від мови інтерфейсу."""
    try:
        return date.fromisoformat(str(value)).strftime("%d.%m.%Y")
    except ValueError:
        return value or "—"


def money(value):
    amount = decimal(f"{float(value or 0):,.2f}".removesuffix(".00"))
    return _("{sum} грн", sum=amount).replace(" ", "\u00a0")


def parse_money(text, label):
    try:
        amount = float(text.strip().replace(",", "."))
    except ValueError:
        raise ValueError(_("{field}: вкажіть число.", field=label)) from None
    if not math.isfinite(amount) or amount < 0:
        raise ValueError(_("{field}: потрібне додатне число або нуль.", field=label))
    return amount


def datetimeformat(timestamp):
    return datetime.fromtimestamp(timestamp).astimezone().strftime(date_format() + " %H:%M")


def filesize(size):
    return _("{size} КБ", size=round(size / 1024)) if size < 1024 * 1024 else _("{size} МБ", size=decimal(f"{size / 1024 / 1024:.1f}"))


def ua_sort_key(text):
    """Український алфавіт: звичайне сортування ставить «і», «ї», «є», «ґ» після «я»."""
    alphabet = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"
    return [(1, alphabet.index(ch)) if ch in alphabet else (0 if ord(ch) < 0x400 else 2, ord(ch)) for ch in text.casefold()]


def tone(name):
    """Стабільний номер пастельного кольору для аватара."""
    return sum(map(ord, str(name).strip().casefold())) % 5


def register(app):
    for fn in (days, localdate, money, datetimeformat, filesize, tone):
        app.add_template_filter(fn)
