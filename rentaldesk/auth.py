"""Вхід, сеанси, CSRF-захист і перевірка ролей."""
import os
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import db, db_path, instance_id
from .i18n import DEFAULT, LANGUAGES, N_, gettext as _
from .version import __version__

bp = Blueprint("auth", __name__)
CLOSE_GRACE_SECONDS = 8
MIN_USERNAME, MIN_PASSWORD = 3, 10
CREDENTIALS_ERROR = N_("Ім’я користувача має містити щонайменше 3 символи, пароль — 10.")


def utc_now():
    return datetime.now(timezone.utc)


def valid_credentials(username, password):
    return len(username) >= MIN_USERNAME and len(password) >= MIN_PASSWORD


def new_password_error(form):
    """Пояснення, чому новий пароль не підходить, або None."""
    if len(form.get("password", "")) < MIN_PASSWORD:
        return _("Новий пароль має містити щонайменше {n} символів.", n=MIN_PASSWORD)
    if form.get("password") != form.get("repeat"):
        return _("Нові паролі не збігаються.")
    return None


def set_password(user_id, password, keep_token=""):
    """Змінює пароль і завершує сеанси користувача, крім указаного."""
    db().execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(password), user_id))
    db().execute("DELETE FROM auth_sessions WHERE user_id=? AND token<>?", (user_id, keep_token))
    db().commit()


def has_users():
    return db().execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None


def drop_session():
    db().execute("DELETE FROM auth_sessions WHERE token=?", (session.get("auth_token", ""),))
    db().commit()
    session.clear()


def check_csrf():
    expected = session.get("csrf_token", "")
    given = request.form.get("csrf_token", "")
    if not expected or not secrets.compare_digest(expected.encode(), given.encode()):
        abort(400, _("Недійсний запит. Оновіть сторінку та спробуйте ще раз."))


def load_user():
    g.user = None
    if request.endpoint == "static":
        return
    if request.method == "POST":
        check_csrf()
    token = session.get("auth_token")
    if not token:
        return
    auth = db().execute("SELECT user_id,close_after FROM auth_sessions WHERE token=?", (token,)).fetchone()
    if not auth or (auth["close_after"] and auth["close_after"] <= utc_now().isoformat()):
        drop_session()
        return
    g.user = db().execute("SELECT * FROM users WHERE id=? AND active=1", (auth["user_id"],)).fetchone()
    if not g.user:
        drop_session()
    elif request.endpoint != "auth.session_closing" and auth["close_after"] is not None:
        db().execute("UPDATE auth_sessions SET close_after=NULL WHERE token=?", (token,))
        db().commit()


def template_context():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(24)
    return {"csrf_token": session["csrf_token"], "user": getattr(g, "user", None)}


def register(app):
    app.before_request(load_user)
    app.context_processor(template_context)


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not g.user:
            return redirect(url_for("auth.login"))
        return fn(*args, **kwargs)
    return wrapped


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapped(*args, **kwargs):
        if g.user["role"] != "admin":
            abort(403)
        return fn(*args, **kwargs)
    return wrapped


@bp.route("/setup", methods=["GET", "POST"])
def setup():
    if has_users():
        return redirect(url_for("auth.login"))
    if request.method == "POST":
        username, password = request.form.get("username", "").strip(), request.form.get("password", "")
        if valid_credentials(username, password):
            db().execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,'admin')", (username, generate_password_hash(password)))
            db().commit()
            flash(_("Обліковий запис адміністратора створено. Увійдіть у систему."), "success")
            return redirect(url_for("auth.login"))
        flash(_(CREDENTIALS_ERROR), "error")
    return render_template("setup.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if not has_users():
        return redirect(url_for("auth.setup"))
    if g.user:
        return redirect(url_for("rentals.index"))
    username = request.form.get("username", "").strip()
    if request.method == "POST":
        row = db().execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
        if row and check_password_hash(row["password_hash"], request.form.get("password", "")):
            session.clear()
            token = secrets.token_urlsafe(32)
            db().execute("DELETE FROM auth_sessions WHERE close_after IS NOT NULL AND close_after<=?", (utc_now().isoformat(),))
            db().execute("INSERT INTO auth_sessions(token,user_id) VALUES(?,?)", (token, row["id"]))
            db().commit()
            session["auth_token"] = token
            return redirect(url_for("rentals.index"))
        flash(_("Неправильне ім’я користувача або пароль."), "error")
    return render_template("login.html", username=username)


@bp.post("/logout")
@login_required
def logout():
    drop_session()
    return redirect(url_for("auth.login"))


@bp.route("/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        if not check_password_hash(g.user["password_hash"], request.form.get("current", "")):
            error = _("Поточний пароль неправильний.")
        else:
            error = new_password_error(request.form)
        if not error:
            set_password(g.user["id"], request.form["password"], keep_token=session["auth_token"])
            flash(_("Пароль змінено."), "success")
            return redirect(url_for("rentals.index"))
        flash(error, "error")
    return render_template("password.html", target=None)


@bp.post("/language")
def set_language():
    language = request.form.get("lang")
    target = request.form.get("next", "")
    # Лише шлях у межах програми: «//сайт» і «/\\сайт» браузер вважає чужою адресою.
    safe = target.startswith("/") and not target.startswith(("//", "/\\"))
    response = redirect(target if safe else url_for("rentals.index"))
    response.set_cookie("lang", language if language in LANGUAGES else DEFAULT, max_age=31536000, samesite="Lax")
    return response


@bp.get("/health")
def health():
    """Стан сервера для панелі керування; номер процесу бачить лише цей комп’ютер."""
    answer = {"app": "RentalDesk", "version": __version__, "instance": instance_id(db_path())}
    if request.remote_addr == "127.0.0.1":
        answer["pid"] = os.getpid()
    return answer


@bp.post("/session/ping")
def session_ping():
    """Підтримує сеанс відкритої вкладки; 401 означає, що сеанс уже завершено."""
    return "", 204 if g.user else 401


@bp.post("/session/closing")
@login_required
def session_closing():
    close_after = (utc_now() + timedelta(seconds=CLOSE_GRACE_SECONDS)).isoformat()
    db().execute("UPDATE auth_sessions SET close_after=? WHERE token=?", (close_after, session["auth_token"]))
    db().commit()
    return "", 204
