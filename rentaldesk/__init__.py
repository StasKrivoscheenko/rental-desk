"""RentalDesk: облік оренди техніки."""
import os
import secrets
from pathlib import Path

from flask import Flask, render_template

from . import auth, clients, equipment, formatting, i18n, rentals, service, users

from .i18n import DEFAULT, LANGUAGES, gettext as _

BASE_DIR = Path(__file__).resolve().parent.parent


def create_app():
    app = Flask(__name__, template_folder=str(BASE_DIR / "templates"), static_folder=str(BASE_DIR / "static"))
    app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_NAME"] = "rentaldesk_session"  # щоб не сплутати сеанс з іншою програмою на цій адресі
    language = os.environ.get("RENTAL_LANGUAGE", DEFAULT)
    app.config["RENTAL_LANGUAGE"] = language if language in LANGUAGES else DEFAULT
    app.config["RENTAL_DB"] = os.environ.get("RENTAL_DB", str(BASE_DIR / "rentals.sqlite3"))

    from .db import close_db
    app.teardown_appcontext(close_db)
    i18n.register(app)
    formatting.register(app)
    auth.register(app)
    for module in (auth, rentals, equipment, clients, service, users):
        app.register_blueprint(module.bp)
    register_errors(app)
    return app


def register_errors(app):
    def page(code, message):
        return render_template("error.html", code=code, message=message), code

    app.register_error_handler(400, lambda e: page(400, getattr(e, "description", _("Некоректний запит."))))
    app.register_error_handler(403, lambda e: page(403, _("У вас немає доступу до цієї сторінки.")))
    app.register_error_handler(404, lambda e: page(404, _("Сторінку не знайдено.")))
    app.register_error_handler(405, lambda e: page(405, _("Цю дію не можна виконати за прямим посиланням.")))
    app.register_error_handler(500, lambda e: page(500, _("Сталася внутрішня помилка. Подробиці записано в журнал сервера.")))
