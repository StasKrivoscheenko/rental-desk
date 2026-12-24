"""Каталог техніки: характеристики, ціни та зайнятість."""
import sqlite3
from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .auth import admin_required, login_required
from .db import db
from .formatting import localdate, parse_money, ua_sort_key
from .i18n import N_, gettext as _

bp = Blueprint("equipment", __name__, url_prefix="/equipment")
# Ці стовпці потрапляють у договір як equipment_<назва>.
CONTRACT_COLUMNS = ("type", "brand", "model", "year", "serial_number", "inventory_number", "condition", "condition_detailed", "configuration")
TEXT_COLUMNS = ("name", *CONTRACT_COLUMNS, "notes")
SEARCH_COLUMNS = ("name", "type", "brand", "model", "serial_number", "inventory_number")
CONDITIONS = {"ready": N_("Готова до оренди"), "maintenance": N_("На ремонті"), "retired": N_("Списана")}
STATE_LABELS = {"free": N_("Вільна"), "rented": N_("В оренді"), "maintenance": N_("На ремонті"), "retired": N_("Списана")}


def contract_fields(item):
    return {"equipment_" + column: item[column] for column in CONTRACT_COLUMNS}


def occupied_until(rental, today):
    """Прострочену техніку ще не повернули, тож сьогодні вона також зайнята."""
    due = date.fromisoformat(rental["due_date"])
    return due if due >= today else today + timedelta(days=1)


def active_rentals():
    """Неповернені оренди за номером техніки, від найранішої."""
    found = {}
    for row in db().execute("""SELECT id,equipment_id,contract_no,customer_name,start_date,due_date FROM rentals
            WHERE status='active' AND equipment_id IS NOT NULL ORDER BY start_date"""):
        found.setdefault(row["equipment_id"], []).append({**dict(row), "until": occupied_until(row, date.today()).isoformat()})
    return found


def find_conflict(equipment_id, start, due, except_rental=None):
    """Оренда, що перетинається з указаними датами. Повернути й видати техніку в один день можна."""
    for rental in active_rentals().get(equipment_id, []):
        if rental["id"] == except_rental:
            continue
        if start == rental["start_date"] or (start < rental["until"] and rental["start_date"] < due):
            return rental
    return None


def conflict_message(rental):
    return _("Ця техніка зайнята: договір № {no}, {name}, {start} – {end}.", no=rental["contract_no"], name=rental["customer_name"],
             start=localdate(rental["start_date"]), end=localdate(rental["due_date"]))


def load_equipment():
    today, rentals = date.today().isoformat(), active_rentals()
    items = []
    for row in db().execute("SELECT * FROM equipment"):
        busy = rentals.get(row["id"], [])
        current = next((r for r in busy if r["start_date"] <= today), None)
        state = "rented" if current else ("free" if row["status"] == "ready" else row["status"])
        items.append({**dict(row), "state": state, "busy": busy, "current": current,
                      "next": next((r for r in busy if r["start_date"] > today), None)})
    return sorted(items, key=lambda item: ua_sort_key(item["name"]))


def get_equipment(equipment_id):
    return db().execute("SELECT * FROM equipment WHERE id=?", (equipment_id,)).fetchone()


@bp.get("")
@login_required
def index():
    query, state = request.args.get("q", "").strip(), request.args.get("state", "all")
    if state not in STATE_LABELS:
        state = "all"
    needle = query.casefold()
    found = [i for i in load_equipment() if any(needle in i[c].casefold() for c in SEARCH_COLUMNS)]
    counts = {"all": len(found), **{s: sum(i["state"] == s for i in found) for s in STATE_LABELS}}
    return render_template("equipment.html", items=[i for i in found if state in ("all", i["state"])], counts=counts,
                           query=query, state_filter=state, state_labels=STATE_LABELS)


def save_equipment(item=None):
    fields = {column: request.form.get(column, "").strip() for column in TEXT_COLUMNS}
    fields["status"] = request.form.get("status", "ready")
    try:
        if not fields["name"]:
            raise ValueError(_("Вкажіть назву техніки."))
        if fields["status"] not in CONDITIONS:
            raise ValueError(_("Невідомий стан техніки."))
        fields["daily_price"] = parse_money(request.form.get("daily_price", ""), _("Ціна за добу"))
        fields["value"] = parse_money(request.form.get("value", "") or "0", _("Вартість техніки"))
        if item:
            db().execute(f"UPDATE equipment SET {','.join(f'{c}=:{c}' for c in fields)} WHERE id=:id", {**fields, "id": item["id"]})
        else:
            db().execute(f"INSERT INTO equipment({','.join(fields)}) VALUES({','.join(':' + c for c in fields)})", fields)
        db().commit()
        return True
    except sqlite3.IntegrityError:
        flash(_("Техніка з таким інвентарним номером уже є."), "error")
    except ValueError as exc:
        flash(str(exc), "error")
    return False


def equipment_form(item=None):
    values = dict(item) if item else {}
    if request.method == "POST":
        values.update(request.form.to_dict())
    return render_template("equipment_form.html", item=values, editing=item, conditions=CONDITIONS)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    if request.method == "POST" and save_equipment():
        flash(_("Техніку додано."), "success")
        return redirect(url_for("equipment.index"))
    return equipment_form()


@bp.route("/<int:equipment_id>/edit", methods=["GET", "POST"])
@login_required
def edit(equipment_id):
    item = get_equipment(equipment_id) or abort(404)
    if request.method == "POST" and save_equipment(item):
        flash(_("Дані техніки оновлено. Уже створені договори не змінилися."), "success")
        return redirect(url_for("equipment.index"))
    return equipment_form(item)


@bp.post("/<int:equipment_id>/delete")
@admin_required
def delete(equipment_id):
    get_equipment(equipment_id) or abort(404)
    if db().execute("SELECT 1 FROM rentals WHERE equipment_id=?", (equipment_id,)).fetchone():
        flash(_("На цю техніку є договори, тому видалити її не можна. Натомість позначте її як списану."), "error")
    else:
        db().execute("DELETE FROM equipment WHERE id=?", (equipment_id,))
        db().commit()
        flash(_("Техніку видалено."), "success")
    return redirect(url_for("equipment.index"))
