"""Клієнти, зібрані з договорів."""
import json
from datetime import date

from flask import Blueprint, render_template, request

from .auth import login_required
from .db import db
from .documents import FORM_FIELDS
from .formatting import ua_sort_key

bp = Blueprint("clients", __name__)
RENTER_FIELDS = [key for key in FORM_FIELDS if key.startswith("renter_")]


def phone_key(phone):
    """Останні 9 цифр: «050 111 22 33» і «+380 50 111 22 33» — той самий номер."""
    return "".join(ch for ch in phone if ch.isdigit())[-9:]


def collect_clients():
    """Групуємо в Python: lower() у SQLite не розуміє кирилицю, тож «Іван» та «іван» були б різними клієнтами."""
    found, today = {}, date.today().isoformat()
    for r in db().execute("SELECT customer_name,customer_phone,status,price,start_date,due_date,contract_data FROM rentals ORDER BY id DESC"):
        phone = r["customer_phone"] or ""
        key = (" ".join(r["customer_name"].casefold().split()), phone_key(phone))
        client = found.setdefault(key, {"name": r["customer_name"], "phone": phone, "rentals": 0, "active": 0, "overdue": 0, "total": 0, "last": "", "fields": {}})
        client["rentals"] += 1
        client["active"] += r["status"] == "active"
        client["overdue"] += r["status"] == "active" and r["due_date"] < today
        client["total"] += r["price"]
        client["last"] = max(client["last"], r["start_date"])
        # Кожен реквізит беремо з найновішого договору, де його заповнено.
        contract = json.loads(r["contract_data"] or "{}")
        for field in RENTER_FIELDS:
            if contract.get(field):
                client["fields"].setdefault(field, contract[field])
    return sorted(found.values(), key=lambda c: ua_sort_key(c["name"].lstrip("«\"' ")))


def client_choices():
    """Дані для вибору клієнта у формі оренди; порожні реквізити теж потрібні, щоб стерти чужі."""
    return [{**{k: c[k] for k in ("name", "phone", "rentals", "overdue", "last")},
             "fields": {field: c["fields"].get(field, "") for field in RENTER_FIELDS}} for c in collect_clients()]


@bp.get("/clients")
@login_required
def index():
    query = request.args.get("q", "").strip()
    needle = query.casefold()
    clients = [c for c in collect_clients() if needle in c["name"].casefold() or needle in c["phone"].casefold()]
    return render_template("clients.html", clients=clients, query=query)
