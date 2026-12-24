"""Стан бази, резервні копії та відновлення."""
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file, session, url_for

from backup_db import backup, copy_database

from .auth import admin_required
from .db import db, db_path, init_db
from .i18n import gettext as _
from .version import __version__

bp = Blueprint("service", __name__, url_prefix="/service")
REQUIRED_TABLES = {"users", "rentals", "auth_sessions"}


def backup_dir():
    return Path(current_app.config.get("RENTAL_BACKUP_DIR", db_path().parent / "backups")).resolve()


def find_backup(filename):
    """Шлях до копії за іменем; будь-що поза папкою копій — 404."""
    target = (backup_dir() / filename).resolve()
    if target.parent != backup_dir() or not target.match("rentaldb_*.sqlite3") or not target.is_file():
        abort(404)
    return target


def make_backup(label, prune=True):
    config_path = os.environ.get("RENTAL_CONFIG")
    return backup(config_path, label, prune) if config_path else copy_database(db_path(), backup_dir(), label)


def open_readonly(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=20))


def verify_backup(path):
    with open_readonly(path) as conn:
        result = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise ValueError(_("Перевірка копії не пройдена: {error}", error=result))
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not REQUIRED_TABLES <= tables:
        raise ValueError(_("Вибраний файл не схожий на базу RentalDesk."))


def load_into_current(path):
    db().commit()
    with open_readonly(path) as source:
        source.backup(db(), pages=128, sleep=0.05)
    if db().execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise RuntimeError(_("Перевірка відновленої бази не пройдена."))
    init_db()  # копія могла бути зроблена старішою версією без нових стовпців


def keep_only_current_session(username):
    """Старі сеанси з копії не мають ожити; поточний адміністратор лишається у системі, якщо він там є."""
    db().execute("DELETE FROM auth_sessions")
    user = db().execute("SELECT id FROM users WHERE username=? AND active=1", (username,)).fetchone()
    if user:
        db().execute("INSERT INTO auth_sessions(token,user_id) VALUES(?,?)", (session["auth_token"], user["id"]))
    db().commit()


@bp.get("")
@admin_required
def index():
    files = [(p, p.stat()) for p in backup_dir().glob("rentaldb_*.sqlite3")]
    backups = [{"name": p.name, "modified": s.st_mtime, "size": s.st_size} for p, s in sorted(files, key=lambda f: f[1].st_mtime, reverse=True)]
    return render_template("service.html", backups=backups, version=__version__, db_size=db_path().stat().st_size,
                           db_check=db().execute("PRAGMA quick_check").fetchone()[0],
                           backup_time=current_app.config.get("RENTAL_BACKUP_TIME", "06:00"),
                           backup_enabled=current_app.config.get("RENTAL_BACKUP_ENABLED", False))


@bp.post("/backup")
@admin_required
def create_backup():
    try:
        flash(_("Резервну копію створено: {file}", file=make_backup("manual").name), "success")
    except Exception as exc:
        current_app.logger.exception("Manual backup failed")
        flash(_("Не вдалося створити резервну копію: {error}", error=exc), "error")
    return redirect(url_for("service.index"))


@bp.get("/backups/<filename>")
@admin_required
def download_backup(filename):
    return send_file(find_backup(filename), as_attachment=True, mimetype="application/vnd.sqlite3")


@bp.post("/restore")
@admin_required
def restore_backup():
    back = redirect(url_for("service.index"))
    if request.form.get("confirmation", "").strip() != "RESTORE":
        flash(_("Для підтвердження відновлення введіть RESTORE."), "error")
        return back
    selected = find_backup(request.form.get("backup_filename", ""))
    username = g.user["username"]
    try:
        verify_backup(selected)
        safety_copy = make_backup("before_restore", prune=False)  # інакше очищення могло б видалити саму вибрану копію
    except Exception as exc:
        current_app.logger.exception("Restore preparation failed")
        flash(_("Базу не змінено: {error}", error=exc), "error")
        return back
    try:
        load_into_current(selected)
    except Exception as exc:
        current_app.logger.exception("Database restore failed")
        try:
            load_into_current(safety_copy)
        except Exception:
            current_app.logger.exception("Failed to roll back after database restore error")
            flash(_("Помилка відновлення, повернути попередню базу також не вдалося. Збережена копія: {file}", file=safety_copy.name), "error")
            return back
        flash(_("Не вдалося відновити базу: {error}. Поточні дані збережено.", error=exc), "error")
        return back
    keep_only_current_session(username)
    flash(_("Базу відновлено з копії {file}. Попередні дані збережено у {copy}.", file=selected.name, copy=safety_copy.name), "success")
    return back
