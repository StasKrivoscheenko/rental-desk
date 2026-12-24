"""Облікові записи працівників."""
import sqlite3

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from .auth import CREDENTIALS_ERROR, admin_required, new_password_error, set_password, valid_credentials
from .db import db
from .i18n import gettext as _

bp = Blueprint("users", __name__, url_prefix="/users")


@bp.route("", methods=["GET", "POST"])
@admin_required
def index():
    if request.method == "POST":
        username, password = request.form.get("username", "").strip(), request.form.get("password", "")
        role = request.form.get("role", "staff")
        if role not in ("admin", "staff"):
            abort(400, _("Невідома роль користувача."))
        if not valid_credentials(username, password):
            flash(_(CREDENTIALS_ERROR), "error")
        else:
            try:
                db().execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)", (username, generate_password_hash(password), role))
                db().commit()
                flash(_("Користувача додано."), "success")
            except sqlite3.IntegrityError:
                flash(_("Таке ім’я користувача вже існує."), "error")
        return redirect(url_for("users.index"))
    users = db().execute("SELECT id,username,role,active FROM users ORDER BY active DESC, username").fetchall()
    return render_template("users.html", users=users)


@bp.route("/<int:user_id>/password", methods=["GET", "POST"])
@admin_required
def reset_password(user_id):
    target = db().execute("SELECT id,username FROM users WHERE id=?", (user_id,)).fetchone() or abort(404)
    if target["id"] == g.user["id"]:  # власний пароль — лише зі знанням поточного
        return redirect(url_for("auth.change_password"))
    if request.method == "POST":
        error = new_password_error(request.form)
        if not error:
            set_password(target["id"], request.form["password"])
            flash(_("Пароль для {name} змінено. Передайте його працівникові особисто.", name=target["username"]), "success")
            return redirect(url_for("users.index"))
        flash(error, "error")
    return render_template("password.html", target=target)


@bp.post("/<int:user_id>/toggle")
@admin_required
def toggle(user_id):
    target = db().execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone() or abort(404)
    if target["id"] == g.user["id"]:
        abort(400, _("Не можна вимкнути власний обліковий запис."))
    db().execute("UPDATE users SET active=? WHERE id=?", (0 if target["active"] else 1, user_id))
    if target["active"]:
        db().execute("DELETE FROM auth_sessions WHERE user_id=?", (user_id,))
    db().commit()
    flash(_("Доступ для {name} вимкнено." if target["active"] else "Доступ для {name} увімкнено.", name=target["username"]), "success")
    return redirect(url_for("users.index"))
