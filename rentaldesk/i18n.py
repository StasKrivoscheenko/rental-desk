"""Переклади інтерфейсу.

Ключ перекладу — український текст із коду. Нова мова: файл locales/<код>.json і рядок у LANGUAGES.
Договір та акт завжди українською: це юридичний текст, а не інтерфейс.
"""
import json
from functools import lru_cache
from pathlib import Path

DEFAULT = "uk"
LANGUAGES = {"uk": "Українська", "ru": "Русский", "en": "English", "pl": "Polski", "cs": "Čeština",
             "de": "Deutsch", "es": "Español", "fr": "Français"}
LOCALES = Path(__file__).resolve().parent / "locales"
# Рядки, потрібні скриптам на сторінці.
JS_MESSAGES = ("{sum} грн", "За прайсом {sum}", "{sum} за добу", "Дата повернення раніша за дату передачі", "день|дні|днів",
               "На ці дати техніка зайнята: договір № {no}, {start} – {end}", "договір|договори|договорів", "Клієнти",
               "без телефону", "Є прострочена", "Дані підставлено: {name}, {contracts}.", "Увага: є неповернена вчасно техніка!", "Очистити")


def N_(text):
    """Позначає рядок для перекладу там, де мова ще невідома."""
    return text


@lru_cache
def catalogue(language):
    path = LOCALES / f"{language}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def translate(language, text, **values):
    text = catalogue(language).get(text, text)
    return text.format(**values) if values else text


def plural_index(language, number):
    """Номер форми в рядку «день|дні|днів»; у мовах із двома формами остання — загальна."""
    n = abs(int(number))
    if language in ("uk", "ru"):
        if n % 10 == 1 and n % 100 != 11:
            return 0
        return 1 if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else -1
    if language == "pl":
        return 0 if n == 1 else (1 if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else -1)
    if language == "cs":
        return 0 if n == 1 else (1 if n in (2, 3, 4) else -1)
    return 0 if n == 1 or (language == "fr" and n == 0) else -1


def current_language():
    from flask import current_app, has_request_context, request
    if not has_request_context():
        return DEFAULT
    chosen = request.cookies.get("lang")
    return chosen if chosen in LANGUAGES else current_app.config["RENTAL_LANGUAGE"]


def gettext(text, **values):
    return translate(current_language(), text, **values)


def ngettext(forms, number):
    language = current_language()
    return f"{number} {translate(language, forms).split('|')[plural_index(language, number)]}"


def register(app):
    app.jinja_env.globals.update(_=gettext, N_=N_, languages=LANGUAGES, current_language=current_language,
                                 js_messages=lambda: {text: gettext(text) for text in JS_MESSAGES})
