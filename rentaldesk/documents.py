"""Договір оренди та акт: поля шаблону, типові значення, перетворення на HTML."""
import html
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

from .formatting import uadate
from .i18n import N_

CONTRACT_TEMPLATE = Path(__file__).resolve().parent.parent / "contract_template.md"
ACT_MARKER = "# АКТ ПРИЙМАННЯ-ПЕРЕДАЧІ ТЕХНІКИ"
TITLES = {"contract": "Договір оренди", "act": "Акт приймання-передачі"}
BLANK = "____________"  # місце, щоб дописати від руки
PLACEHOLDER = re.compile(r"{{\s*([^{}]+?)\s*}}")
UA_MONTHS = ("січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня", "вересня", "жовтня", "листопада", "грудня")

# Порядок полів тут визначає порядок полів у формі.
FIELD_GROUPS = [
    (N_("Орендодавець"), {
        "lessor_name": N_("ПІБ або назва підприємства"), "lessor_status": N_("Статус (ФОП, ТОВ тощо)"),
        "lessor_tax_id": N_("РНОКПП / ЄДРПОУ"), "lessor_representative": N_("Представник"),
        "lessor_basis": N_("Підстава повноважень представника"), "lessor_phone": N_("Телефон"),
        "lessor_email": N_("Електронна пошта"), "lessor_address": N_("Адреса"), "lessor_bank_details": N_("Банківські реквізити"),
    }),
    (N_("Орендар"), {
        "renter_status": N_("Статус (фізична особа, ФОП, ТОВ тощо)"), "renter_tax_id": N_("РНОКПП / ЄДРПОУ"),
        "renter_document": N_("Паспорт / ID-картка"), "renter_representative": N_("Представник"),
        "renter_email": N_("Електронна пошта"), "renter_address": N_("Адреса"),
    }),
    (N_("Техніка"), {
        "equipment_type": N_("Тип / категорія"), "equipment_brand": N_("Марка"), "equipment_model": N_("Модель"),
        "equipment_year": N_("Рік випуску"), "equipment_serial_number": N_("Серійний номер"),
        "equipment_inventory_number": N_("Інвентарний номер"), "equipment_condition": N_("Стан під час передачі"),
        "equipment_condition_detailed": N_("Детальний опис стану"), "equipment_configuration": N_("Комплектація"),
    }),
    (N_("Оплата та інші умови"), {
        "rent_price": N_("Тариф, грн за обраний період"), "rent_period": N_("Одиниця тарифу (добу, зміну, тиждень)"),
        "payment_method": N_("Спосіб оплати"), "deposit_amount": N_("Застава, грн"),
        "late_return_penalty": N_("Штраф за прострочення, грн"), "late_return_period": N_("Період штрафу (добу, годину тощо)"),
        "payment_terms": N_("Порядок оплати"), "deposit_return_terms": N_("Порядок повернення застави"),
        "transfer_notes": N_("Примітки щодо передачі"), "claims_at_transfer": N_("Зауваження щодо стану під час передачі"),
    }),
]
FORM_FIELDS = ["city"] + [key for _title, fields in FIELD_GROUPS for key in fields]
LONG_FIELDS = {"lessor_address", "lessor_bank_details", "renter_address", "equipment_configuration", "equipment_condition_detailed",
               "payment_terms", "deposit_return_terms", "transfer_notes", "claims_at_transfer"}
# Що потрапить у документ, якщо поле залишити порожнім.
DOCUMENT_DEFAULTS = {
    "rent_period": "добу", "payment_terms": "За домовленістю Сторін.", "payment_method": "готівковий / безготівковий розрахунок",
    "deposit_amount": "0", "deposit_return_terms": "Після повернення техніки та перевірки її стану.",
    "late_return_penalty": "0", "late_return_period": "добу", "equipment_condition": "Справний",
    "equipment_condition_detailed": "Справний стан, без видимих пошкоджень.",
    "equipment_configuration": "Згідно з фактично переданою комплектацією.",
    "claims_at_transfer": "Зауважень немає.", "transfer_notes": "Приміток немає.", "renter_status": "Фізична особа",
}
# Ці поля переносяться з попереднього договору в новий.
CARRIED_FIELDS = {key for key in FORM_FIELDS if key.startswith("lessor_")} | {
    "city", "rent_period", "payment_terms", "payment_method", "deposit_return_terms", "late_return_penalty",
    "late_return_period", "claims_at_transfer", "equipment_condition", "equipment_condition_detailed", "equipment_configuration",
}


def rental_days(start, end):
    return max(1, (date.fromisoformat(end) - date.fromisoformat(start)).days)


def city_line(city):
    """У шаблоні немає «м.», тож додаємо його, лише якщо тип населеного пункту не вказано."""
    if not city or re.match(r"(м|с|смт|с-ще|селище|село|місто)[.\s]", city, re.IGNORECASE):
        return city or "м. " + BLANK
    return "м. " + city


def daily_rate(row, period):
    """Тариф за добу рахуємо із загальної суми; для інших періодів його має вказати працівник."""
    if not period.casefold().startswith(("доб", "ден", "дн")):
        return BLANK
    return f"{row['price'] / rental_days(row['start_date'], row['due_date']):.2f}"


def contract_date(row):
    """Дата створення запису, але не пізніше дати передачі. Не змінюється під час повторного друку."""
    start = date.fromisoformat(row["start_date"])
    try:
        created = datetime.fromisoformat(row["created_at"]).replace(tzinfo=timezone.utc).astimezone().date()
    except (TypeError, ValueError):
        return start
    return min(created, start)


def contract_values(row):
    entered = {k: v for k, v in json.loads(row["contract_data"] or "{}").items() if v}
    values = {"renter_representative": row["customer_name"], **DOCUMENT_DEFAULTS, **entered}
    signed, transfer = contract_date(row), date.fromisoformat(row["start_date"])
    values.update({
        "contract_number": row["contract_no"],
        "contract_date": f"{signed.day:02}", "contract_month": UA_MONTHS[signed.month - 1], "contract_year": signed.year,
        "transfer_date": f"{transfer.day:02}", "transfer_month": UA_MONTHS[transfer.month - 1], "transfer_year": transfer.year,
        "rent_start_datetime": uadate(row["start_date"]), "rent_end_datetime": uadate(row["due_date"]),
        "total_rent_price": f"{row['price']:.2f}",
        "renter_name": entered.get("renter_name") or row["customer_name"],
        "renter_phone": entered.get("renter_phone") or row["customer_phone"] or BLANK,
        "equipment_name": entered.get("equipment_name") or row["equipment"],
        "rent_price": entered.get("rent_price") or daily_rate(row, values["rent_period"]),
        "city": city_line(values.get("city", "").strip()),
        "payment_method": values["payment_method"].rstrip(". "),
    })
    return {key: str(value) for key, value in values.items()}


def markdown_to_html(source):
    """Мінімальний Markdown: заголовки, списки, абзаци, **жирний**, ---."""
    body, paragraph, items = [], [], []

    def inline(value):
        return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(value))

    def flush():
        if paragraph:
            body.append("<p>" + "<br>".join(paragraph) + "</p>")
            paragraph.clear()
        if items:
            body.append("<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>")
            items.clear()

    for line in map(str.strip, source.splitlines()):
        heading = re.match(r"(#{1,3}) (.+)", line)
        if not line:
            flush()
        elif heading:
            flush()
            level = len(heading[1])
            body.append(f"<h{level}>{inline(heading[2])}</h{level}>")
        elif line == "---":
            flush()
            body.append("<hr>")
        elif line.startswith("* "):
            if paragraph:
                flush()
            items.append(inline(line[2:]))
        else:
            if items:
                flush()
            paragraph.append(inline(line))
    flush()
    return "\n".join(body)


def document_body(row, document_type):
    contract, act = CONTRACT_TEMPLATE.read_text(encoding="utf-8").split(ACT_MARKER, 1)
    source = ACT_MARKER + act if document_type == "act" else contract.strip().removesuffix("---")
    values = contract_values(row)

    def substitute(match):
        return html.escape(values.get(match[1], BLANK)).replace("\r\n", "\n").replace("\n", "<br>")

    return PLACEHOLDER.sub(substitute, markdown_to_html(source))
