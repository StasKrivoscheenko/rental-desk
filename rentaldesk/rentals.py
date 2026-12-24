"""Реєстр оренд: перелік, форма, повернення, документи, експорт."""
import csv
import io
import json
import re
import sqlite3
from datetime import date

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for

from . import documents, equipment
from .auth import admin_required, login_required
from .clients import client_choices
from .db import db
from .formatting import days, parse_money
from .i18n import N_, gettext as _

bp = Blueprint("rentals", __name__)
RENTAL_FIELDS = ("contract_no", "customer_name", "customer_phone", "equipment", "price", "start_date", "due_date", "notes")
REQUIRED_FIELDS = ("contract_no", "customer_name", "equipment", "start_date", "due_date")
SEARCH_FIELDS = ("contract_no", "customer_name", "customer_phone", "equipment")
STATE_LABELS = {"active": N_("В оренді"), "due_today": N_("Повернути сьогодні"), "overdue": N_("Прострочено"), "returned": N_("Повернуто")}
STATUS_FILTERS = ("all", "active", "due_today", "overdue", "returned")


def rental_state(row, today):
    if row["status"] == "returned":
        return "returned"
    if row["due_date"] < today:
        return "overdue"
    return "due_today" if row["due_date"] == today else "active"


def matches_status(state, status):
    # «В оренді» охоплює всю неповернену техніку, зокрема прострочену.
    return status == "all" or state == status or (status == "active" and state != "returned")


def load_rentals():
    """Активні — від найближчого строку, повернуті — від найновіших."""
    today = date.today().isoformat()
    rows = db().execute("""SELECT r.*, u.username AS author FROM rentals r LEFT JOIN users u ON u.id=r.created_by
        ORDER BY r.status='returned', CASE WHEN r.status='active' THEN r.due_date END, r.returned_at DESC, r.id DESC""").fetchall()
    return [{**dict(row), "state": rental_state(row, today)} for row in rows]


def filtered_rentals():
    rentals = load_rentals()
    query = request.args.get("q", "").strip()
    status = request.args.get("status", "all")
    if status not in STATUS_FILTERS:
        status = "all"
    needle = query.casefold()
    found = [r for r in rentals if any(needle in (r[f] or "").casefold() for f in SEARCH_FIELDS)]
    counts = {s: sum(matches_status(r["state"], s) for r in found) for s in STATUS_FILTERS}
    return [r for r in found if matches_status(r["state"], status)], counts, query, status


def add_timeline(rental):
    """Скільки строку оренди минуло (0–100 %) та підпис для таблиці."""
    try:
        start, due, today = date.fromisoformat(rental["start_date"]), date.fromisoformat(rental["due_date"]), date.today()
    except ValueError:  # некоректна дата в старому записі не має ламати весь реєстр
        return {**rental, "progress": 0, "note": _("перевірте дати")}
    left = (due - today).days
    if rental["state"] == "returned":
        progress, note = 100, ""
    elif left < 0:
        progress, note = 100, _("запізнення {days}", days=days(-left))
    elif today < start:
        progress, note = 0, _("почнеться через {days}", days=days((start - today).days))
    else:
        progress = round(100 * (today - start).days / max(1, (due - start).days)) if left else 100
        note = _("ще {days}", days=days(left)) if left else _("останній день")
    return {**rental, "progress": progress, "note": note}


@bp.get("/")
@login_required
def index():
    rentals, counts, query, status = filtered_rentals()
    return render_template("index.html", rentals=[add_timeline(r) for r in rentals], counts=counts, query=query,
                           status_filter=status, state_labels=STATE_LABELS)


def safe_cell(value):
    """Не даємо Excel виконати вміст клітинки як формулу."""
    text = str(value or "")
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


@bp.get("/rentals/export")
@login_required
def export_rentals():
    rentals, _counts, _query, _status = filtered_rentals()
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
    writer.writerow([_("Номер договору"), _("Клієнт"), _("Телефон"), _("Техніка"), _("Вартість, грн"), _("Дата передачі"), _("Дата повернення"), _("Статус"), _("Фактичне повернення"), _("Примітка")])
    for r in rentals:
        writer.writerow([safe_cell(r["contract_no"]), safe_cell(r["customer_name"]), safe_cell(r["customer_phone"]), safe_cell(r["equipment"]),
                         f"{r['price']:.2f}".replace(".", ","), r["start_date"], r["due_date"], _(STATE_LABELS[r["state"]]), r["returned_at"] or "", safe_cell(r["notes"])])
    filename = f"rental-list-{date.today().isoformat()}.csv"
    return Response("\ufeff" + output.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def get_rental(rental_id):
    rental = db().execute("SELECT * FROM rentals WHERE id=?", (rental_id,)).fetchone()
    return rental or abort(404)


def parse_rental(form):
    """Повертає значення для бази або ValueError із поясненням для працівника."""
    fields = {key: form.get(key, "").strip() for key in RENTAL_FIELDS}
    if not all(fields[key] for key in REQUIRED_FIELDS):
        raise ValueError(_("Заповніть усі обов’язкові поля."))
    fields["price"] = parse_money(fields["price"], _("Загальна вартість"))
    try:
        start, due = date.fromisoformat(fields["start_date"]), date.fromisoformat(fields["due_date"])
    except ValueError:
        raise ValueError(_("Перевірте дати: одна з них некоректна.")) from None
    if due < start:
        raise ValueError(_("Дата повернення не може бути раніше за дату передачі."))
    fields["start_date"], fields["due_date"] = start.isoformat(), due.isoformat()
    return fields


def pick_equipment(fields, contract, rental):
    """Перевіряє вибрану з каталогу техніку й дописує її характеристики в порожні поля договору."""
    raw_id = request.form.get("equipment_id", "")
    fields["equipment_id"] = None
    if not raw_id:
        return
    item = equipment.get_equipment(int(raw_id)) if raw_id.isdecimal() else None
    if not item:
        raise ValueError(_("Вибраної техніки вже немає в каталозі."))
    if item["status"] != "ready" and not (rental and rental["equipment_id"] == item["id"]):
        raise ValueError(_("Ця техніка на ремонті або списана."))
    # Повернуту оренду можна виправляти: техніку вона вже не займає.
    if not rental or rental["status"] == "active":
        conflict = equipment.find_conflict(item["id"], fields["start_date"], fields["due_date"], rental["id"] if rental else None)
        if conflict:
            raise ValueError(equipment.conflict_message(conflict))
    fields["equipment_id"] = item["id"]
    for key, value in equipment.contract_fields(item).items():
        contract[key] = contract.get(key) or value


def contract_defaults(rental=None):
    if rental:
        return json.loads(rental["contract_data"] or "{}")
    previous = db().execute("SELECT contract_data FROM rentals ORDER BY id DESC LIMIT 1").fetchone()
    saved = json.loads(previous["contract_data"] or "{}") if previous else {}
    return {key: value for key, value in saved.items() if key in documents.CARRIED_FIELDS}


def save_rental(rental=None):
    """Зберігає форму. True — збережено, False — користувачу показано помилку."""
    try:
        fields = parse_rental(request.form)
        saved = json.loads(rental["contract_data"] or "{}") if rental else {}
        saved.update({key: request.form.get(key, "").strip() for key in documents.FORM_FIELDS})
        db().execute("BEGIN IMMEDIATE")  # щоб двоє працівників не видали ту саму техніку одночасно
        pick_equipment(fields, saved, rental)
        fields["contract_data"] = json.dumps(saved, ensure_ascii=False)
        if rental:
            assignments = ",".join(f"{key}=:{key}" for key in fields)
            db().execute(f"UPDATE rentals SET {assignments} WHERE id=:id", {**fields, "id": rental["id"]})
        else:
            fields["created_by"] = g.user["id"]
            db().execute(f"INSERT INTO rentals({','.join(fields)}) VALUES({','.join(':' + key for key in fields)})", fields)
        db().commit()
        return True
    except sqlite3.IntegrityError:
        flash(_("Такий номер договору вже існує."), "error")
    except ValueError as exc:
        flash(str(exc), "error")
    db().rollback()
    return False


def rental_form(rental=None):
    values, contract = dict(rental) if rental else {}, contract_defaults(rental)
    if request.method == "POST":
        values.update({key: request.form.get(key, "") for key in RENTAL_FIELDS})
        contract.update({key: request.form.get(key, "") for key in documents.FORM_FIELDS})
        values["equipment_id"] = request.form.get("equipment_id", type=int)
    items = [i for i in equipment.load_equipment() if i["status"] == "ready" or i["id"] == values.get("equipment_id")]
    chosen = next((i for i in items if i["id"] == request.args.get("equipment_id", type=int)), None)
    if chosen and request.method == "GET" and not rental:  # перехід із каталогу кнопкою «Здати»
        values.update(equipment_id=chosen["id"], equipment=chosen["name"])
        contract.update({**equipment.contract_fields(chosen), "rent_period": "добу"})
    catalogue = {i["id"]: {"name": i["name"], "price": i["daily_price"], "fields": equipment.contract_fields(i),
                           "busy": [{k: r[k] for k in ("id", "contract_no", "start_date", "due_date", "until")} for r in i["busy"]]} for i in items}
    return render_template("rental_form.html", rental=values, contract=contract, items=items, catalogue=catalogue, clients=client_choices(), groups=documents.FIELD_GROUPS,
                           long_fields=documents.LONG_FIELDS, placeholders=documents.DOCUMENT_DEFAULTS)


@bp.route("/rentals/new", methods=["GET", "POST"])
@login_required
def new_rental():
    if request.method == "POST" and save_rental():
        flash(_("Оренду та документи створено."), "success")
        return redirect(url_for("rentals.index"))
    return rental_form()


@bp.route("/rentals/<int:rental_id>/edit", methods=["GET", "POST"])
@login_required
def edit_rental(rental_id):
    rental = get_rental(rental_id)
    if request.method == "POST" and save_rental(rental):
        flash(_("Дані оренди та документи оновлено."), "success")
        return redirect(url_for("rentals.index"))
    return rental_form(rental)


@bp.get("/rentals/<int:rental_id>/document/<any(contract, act):document_type>")
@login_required
def rental_document(rental_id, document_type):
    rental = get_rental(rental_id)
    download = request.args.get("download") == "1"
    page = render_template("document.html", rental=rental, document_type=document_type, titles=documents.TITLES,
                           body=documents.document_body(rental, document_type), download=download)
    if not download:
        return page
    number = re.sub(r"[^A-Za-z0-9_-]+", "_", rental["contract_no"]).strip("_") or str(rental_id)
    name = "dogovir" if document_type == "contract" else "akt-pryimannya-peredachi"
    return Response(page, mimetype="text/html", headers={"Content-Disposition": f'attachment; filename="{name}-{number}.html"'})


@bp.post("/rentals/<int:rental_id>/return")
@login_required
def return_rental(rental_id):
    get_rental(rental_id)
    changed = db().execute("UPDATE rentals SET status='returned', returned_at=? WHERE id=? AND status='active'", (date.today().isoformat(), rental_id)).rowcount
    db().commit()
    flash(_("Повернення зафіксовано.") if changed else _("Цю техніку вже повернуто."), "success")
    return redirect(url_for("rentals.index"))


@bp.post("/rentals/<int:rental_id>/reopen")
@login_required
def reopen_rental(rental_id):
    rental = get_rental(rental_id)
    if rental["equipment_id"] and rental["status"] == "returned":
        until = equipment.occupied_until(rental, date.today()).isoformat()
        conflict = equipment.find_conflict(rental["equipment_id"], rental["start_date"], until, rental_id)
        if conflict:
            flash(_("Поновити не можна.") + " " + equipment.conflict_message(conflict), "error")
            return redirect(url_for("rentals.index"))
    db().execute("UPDATE rentals SET status='active', returned_at=NULL WHERE id=?", (rental_id,))
    db().commit()
    flash(_("Повернення скасовано, оренда знову активна."), "success")
    return redirect(url_for("rentals.index"))


@bp.post("/rentals/<int:rental_id>/delete")
@admin_required
def delete_rental(rental_id):
    get_rental(rental_id)
    db().execute("DELETE FROM rentals WHERE id=?", (rental_id,))
    db().commit()
    flash(_("Запис оренди видалено."), "success")
    return redirect(url_for("rentals.index"))
