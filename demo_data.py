"""Демо-дані для перевірки програми: техніка, вигадані клієнти та їхні оренди.

python demo_data.py            додати
python demo_data.py --remove   прибрати (ваші записи не зачіпаються)

Усі демо-договори мають номер «ДЕМО-…», а техніка — інвентарний номер «ДЕМО-…».
"""
import argparse
import json
import sys
from datetime import date, timedelta

from app import app, init_db
from backup_db import copy_database
from rentaldesk import equipment
from rentaldesk.db import db, db_path
from rentaldesk.rentals import contract_defaults

PREFIX = "ДЕМО-"
# назва, тип, марка, модель, рік, комплектація, вартість, ціна за добу, стан
EQUIPMENT = [
    ("Міні-екскаватор JCB 8018", "Землерийна техніка", "JCB", "8018 CTS", "2021", "Ковші 300 і 600 мм, ключі, інструкція", 980000, 3200, "ready"),
    ("Навантажувач Bobcat S450", "Навантажувачі", "Bobcat", "S450", "2020", "Ківш, вила для палет", 1250000, 3900, "ready"),
    ("Генератор Honda EU22i", "Електростанції", "Honda", "EU22i", "2023", "Кабель 5 м, каністра 10 л", 54000, 600, "ready"),
    ("Генератор дизельний 10 кВт", "Електростанції", "Hyundai", "DHY 12000LE", "2022", "Акумулятор, комплект коліс", 145000, 1400, "ready"),
    ("Віброплита Weber CF2", "Ущільнення ґрунту", "Weber", "CF2 Hd", "2020", "Гумовий килимок для плитки", 62000, 550, "ready"),
    ("Бетонозмішувач 180 л", "Бетонні роботи", "Limex", "190 LS", "2022", "Без додаткового обладнання", 21000, 350, "ready"),
    ("Відбійний молоток Makita HM1812", "Електроінструмент", "Makita", "HM1812", "2023", "Кейс, піка, зубило", 58000, 700, "ready"),
    ("Перфоратор Bosch GBH 5-40", "Електроінструмент", "Bosch", "GBH 5-40 D", "2024", "Кейс, 5 бурів, піка", 24000, 320, "ready"),
    ("Будівельні риштування, 40 м²", "Висотні роботи", "Atlant", "РР-40", "2019", "Рами, настили, 4 опори, драбина", 48000, 480, "ready"),
    ("Ножичний підйомник 8 м", "Висотні роботи", "Genie", "GS-1932", "2018", "Зарядний пристрій, 2 пояси безпеки", 430000, 2100, "ready"),
    ("Теплова гармата 30 кВт", "Обігрів", "Master", "BLP 33 M", "2021", "Редуктор, газовий шланг 2 м", 19000, 280, "maintenance"),
    ("Мийка високого тиску", "Прибирання", "Kärcher", "K 5", "2015", "Пістолет, 2 насадки", 9000, 200, "retired"),
]
# Люди вигадані, номери телефонів не існують.
CLIENTS = ["Андрій Мельник", "Оксана Гончар", "Ігор Савчук", "Наталія Бойко", "ТОВ «Демо Буд»", "Євген Кравець",
           "Юлія Лисенко", "ФОП Демченко Роман", "Їжакевич Павло", "Ганна Ткач"]
# техніка, клієнт, початок і кінець відносно сьогодні, день повернення (None — ще не повернуто)
RENTALS = [
    (0, 4, -9, -2, None), (6, 2, -5, -1, None),
    (4, 0, -3, 0, None), (7, 7, -1, 0, None),
    (2, 1, -2, 4, None), (8, 4, -10, 12, None), (9, 5, 0, 3, None),
    (1, 7, 3, 8, None), (2, 3, 6, 9, None),
    (5, 6, -14, -9, -9), (3, 8, -21, -15, -14), (0, 0, -30, -26, -26), (7, 9, -40, -33, -33), (1, 4, -60, -50, -49),
]


def day(offset):
    return (date.today() + timedelta(days=offset)).isoformat()


def is_present():
    return db().execute("SELECT 1 FROM equipment WHERE inventory_number LIKE ? UNION SELECT 1 FROM rentals WHERE contract_no LIKE ?",
                        (PREFIX + "%", PREFIX + "%")).fetchone() is not None


def add():
    # Нова оренда бере реквізити з останнього договору, тож демо-договори мають нести ваші, а не порожні.
    carried = contract_defaults()
    items = []
    for number, (name, kind, brand, model, year, configuration, value, daily, status) in enumerate(EQUIPMENT, 1):
        cursor = db().execute("""INSERT INTO equipment(name,type,brand,model,year,serial_number,inventory_number,condition,
            condition_detailed,configuration,value,daily_price,status,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'Демо-запис')""",
            (name, kind, brand, model, year, f"SN-DEMO-{number:04}", f"{PREFIX}{number:02}", "Справний",
             "Справний стан, незначні сліди використання.", configuration, value, daily, status))
        items.append(equipment.get_equipment(cursor.lastrowid))
    for number, (item, client, start, due, returned) in enumerate(RENTALS, 1):
        item = items[item]
        contract = {**carried, **equipment.contract_fields(item), "rent_period": "добу", "renter_address": "м. Київ, вул. Прикладна, 1"}
        db().execute("""INSERT INTO rentals(contract_no,customer_name,customer_phone,equipment,equipment_id,price,start_date,due_date,
            status,returned_at,notes,contract_data) VALUES(?,?,?,?,?,?,?,?,?,?,'Демо-запис',?)""",
            (f"{PREFIX}{number:02}", CLIENTS[client], f"+380 00 000 00 {client + 1:02}", item["name"], item["id"],
             item["daily_price"] * max(1, due - start), day(start), day(due),
             "active" if returned is None else "returned", None if returned is None else day(returned),
             json.dumps(contract, ensure_ascii=False)))
    db().commit()
    print(f"Додано техніки: {len(EQUIPMENT)}, клієнтів: {len(CLIENTS)}, оренд: {len(RENTALS)}.")


def remove():
    rentals = db().execute("DELETE FROM rentals WHERE contract_no LIKE ?", (PREFIX + "%",)).rowcount
    removed = db().execute("""DELETE FROM equipment WHERE inventory_number LIKE ?
        AND id NOT IN (SELECT equipment_id FROM rentals WHERE equipment_id IS NOT NULL)""", (PREFIX + "%",)).rowcount
    db().commit()
    print(f"Прибрано оренд: {rentals}, техніки: {removed}.")
    if is_present():
        print("Частину демо-техніки залишено: на неї є ваші договори.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--remove", action="store_true")
    args = parser.parse_args()
    with app.app_context():
        init_db()
        if is_present() != args.remove:
            sys.exit("Демо-даних у базі немає." if args.remove else "Демо-дані вже додано. Прибрати: python demo_data.py --remove")
        if args.remove and input("Прибрати всі демо-договори й демо-техніку? Введіть REMOVE: ").strip() != "REMOVE":
            sys.exit("Скасовано, нічого не змінено.")
        print("Резервна копія:", copy_database(db_path(), db_path().parent / "backups", "before_demo"))
        remove() if args.remove else add()
