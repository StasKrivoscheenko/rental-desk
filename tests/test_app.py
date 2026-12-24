"""Запуск: python -m unittest discover tests"""
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from werkzeug.security import generate_password_hash

from rentaldesk import create_app
from rentaldesk.db import init_db
from rentaldesk.i18n import LANGUAGES

HASH = generate_password_hash("long-password", method="pbkdf2:sha256:1000")


def day(offset):
    return (date.today() + timedelta(days=offset)).isoformat()


class AppTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"
        os.environ.pop("RENTAL_CONFIG", None)
        os.environ["RENTAL_DB"] = str(self.path)
        self.addCleanup(os.environ.pop, "RENTAL_DB")
        self.app = create_app()
        with self.app.app_context():
            init_db()
        self.sql("INSERT INTO users(username,password_hash,role) VALUES('admin',?,'admin'),('staff',?,'staff')", HASH, HASH)
        self.client = self.login("admin")

    def sql(self, query, *args):
        with closing(sqlite3.connect(self.path)) as conn:
            rows = conn.execute(query, args).fetchall()
            conn.commit()
            return rows

    def post(self, url, client=None, **data):
        client = client or self.client
        with client.session_transaction() as session:
            token = session.setdefault("csrf_token", "test")
        return client.post(url, data={"csrf_token": token, **data}, follow_redirects=True)

    def login(self, username):
        client = self.app.test_client()
        self.assertIn("Вийти", self.post("/login", client, username=username, password="long-password").text)
        return client

    def add(self, **data):
        fields = {"contract_no": "1/2026", "customer_name": "Іван Коваль", "equipment": "Генератор", "price": "1000", "start_date": day(0), "due_date": day(4)}
        return self.post("/rentals/new", **{**fields, **data})

    def document(self, kind="contract", query=""):
        return self.client.get(f"/rentals/1/document/{kind}{query}").text

    def test_pages_open(self):
        self.add()
        for url in ("/", "/equipment", "/equipment/new", "/clients", "/service", "/users", "/password", "/users/2/password", "/rentals/new", "/rentals/1/edit", "/rentals/export", "/rentals/1/document/act"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_access_rules(self):
        self.add()
        staff = self.login("staff")
        self.assertEqual(staff.get("/users").status_code, 403)
        self.assertEqual(self.post("/rentals/1/delete", staff).status_code, 403)
        self.assertEqual(self.app.test_client().get("/").status_code, 302)
        self.assertEqual(self.client.post("/rentals/1/return").status_code, 400)
        self.assertEqual(self.client.post("/rentals/1/return", data={"csrf_token": "ї"}).status_code, 400)

    def test_rejects_bad_values(self):
        for bad in ({"price": "nan"}, {"price": "inf"}, {"price": "-1"}, {"start_date": "abc"}, {"due_date": day(-1)}, {"customer_name": " "}):
            self.assertIn("toast error", self.add(**bad).text, bad)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM rentals"), [(0,)])
        self.add()
        self.assertIn("вже існує", self.add().text)

    def test_contract_text(self):
        self.add(city="м. Київ", payment_method="Готівка.", lessor_address="вул. Перша\r\nбуд. 2", lessor_name="{{city}} <b>")
        text = self.document()
        self.assertNotIn("м. м.", text)
        self.assertNotIn("Готівка..", text)
        self.assertIn("вул. Перша<br>буд. 2", text)
        self.assertIn("{{city}} &lt;b&gt;", text)
        self.assertIn("250.00 грн / добу", text)
        self.assertIn(date.today().strftime("%d.%m.%Y"), text)

    def test_tariff_for_other_periods_is_not_guessed(self):
        self.add(rent_period="тиждень")
        self.assertIn("____________ грн / тиждень", self.document())

    def test_document_date_is_stable(self):
        self.add()
        self.sql("UPDATE rentals SET created_at='2026-03-05 10:00:00', start_date='2026-03-07', due_date='2026-03-09'")
        self.assertIn("«05» березня 2026", self.document())
        self.assertIn("«07» березня 2026", self.document("act"))

    def test_download_has_no_toolbar(self):
        self.add()
        self.assertNotIn("<script", self.document(query="?download=1"))

    def test_quote_in_contract_number_cannot_break_out(self):
        self.add(contract_no="1'); alert(1); ('")
        self.assertNotIn("onsubmit", self.client.get("/").text)

    def test_return_and_reopen(self):
        self.add()
        self.post("/rentals/1/return")
        self.assertEqual(self.sql("SELECT status,returned_at FROM rentals"), [("returned", day(0))])
        self.post("/rentals/1/reopen")
        self.assertEqual(self.sql("SELECT status,returned_at FROM rentals"), [("active", None)])
        self.assertEqual(self.post("/rentals/99/return").status_code, 404)

    def test_edit_keeps_unknown_contract_fields(self):
        self.add()
        self.sql("""UPDATE rentals SET contract_data='{"renter_name":"ТОВ Старе"}'""")
        self.post("/rentals/1/edit", contract_no="2/2026", customer_name="Іван", equipment="Дриль", price="5", start_date=day(0), due_date=day(1))
        self.assertIn("ТОВ Старе", self.document())

    def test_filters(self):
        for number, start, due in (("late", -5, -1), ("today", -5, 0), ("future", 0, 5)):
            self.add(contract_no=number, start_date=day(start), due_date=day(due))
        for status, expected in (("overdue", ["late"]), ("due_today", ["today"]), ("active", ["late", "today", "future"]), ("returned", [])):
            found = re.findall(r'contract-no">(\w+)<', self.client.get(f"/?status={status}").text)
            self.assertEqual(found, expected)

    def test_clients_merge_cyrillic_case(self):
        self.add(customer_phone="+380 50 1")
        self.add(contract_no="2", customer_name="іван  коваль", customer_phone="+380-50-1")
        self.assertEqual(self.client.get("/clients").text.count("Показати договори"), 1)

    def test_client_choices_collect_latest_details(self):
        self.add(customer_phone="+380 50 111 22 33", renter_document="АА 1", renter_address="Стара")
        self.add(contract_no="2", customer_phone="050 111-22-33", renter_address="Нова", start_date=day(-5), due_date=day(-1))
        page = self.client.get("/rentals/new").text
        clients = json.loads(re.search(r'id="clients">(.*?)</script>', page, re.S)[1])
        self.assertEqual(len(clients), 1)
        self.assertEqual((clients[0]["rentals"], clients[0]["overdue"]), (2, 1))
        self.assertEqual(clients[0]["fields"]["renter_address"], "Нова")
        self.assertEqual(clients[0]["fields"]["renter_document"], "АА 1")
        self.assertEqual(clients[0]["fields"]["renter_email"], "")

    def test_closing_tab_ends_session(self):
        self.post("/session/closing")
        self.assertEqual(self.post("/session/ping").status_code, 204)
        self.assertEqual(self.sql("SELECT close_after FROM auth_sessions"), [(None,)])
        self.sql("UPDATE auth_sessions SET close_after='2020'")
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertEqual(self.post("/session/ping").status_code, 401)

    def test_disabling_user_ends_access(self):
        staff = self.login("staff")
        self.post("/users/2/toggle")
        self.assertEqual(staff.get("/").status_code, 302)

    def add_equipment(self, **data):
        fields = {"name": "Екскаватор", "daily_price": "250", "value": "90000", "brand": "JCB", "serial_number": "SN-7", "status": "ready"}
        return self.post("/equipment/new", **{**fields, **data})

    def test_equipment_fills_contract(self):
        self.add_equipment()
        self.assertIn('value="Екскаватор"', self.client.get("/rentals/new?equipment_id=1").text)
        self.add(equipment="Екскаватор", equipment_id="1")
        text = self.document()
        self.assertIn("JCB", text)
        self.assertIn("SN-7", text)
        page = self.client.get("/equipment?state=rented").text
        self.assertIn("Іван Коваль, до", page)

    def test_equipment_cannot_be_rented_twice(self):
        self.add_equipment()
        self.add(equipment_id="1")  # дні 0–4
        for start, due, allowed in ((2, 3, False), (0, 0, False), (-3, 1, False), (-3, 9, False), (4, 6, True), (-3, 0, True)):
            number = f"n{start}{due}"
            page = self.add(contract_no=number, equipment_id="1", start_date=day(start), due_date=day(due)).text
            self.assertEqual("зайнята" not in page, allowed, (start, due))
            self.sql("DELETE FROM rentals WHERE contract_no=?", number)
        edited = {"customer_name": "Іван", "equipment": "Екскаватор", "price": "5", "start_date": day(1), "due_date": day(5), "equipment_id": "1"}
        self.assertIn("оновлено", self.post("/rentals/1/edit", contract_no="1/2026", **edited).text)

    def test_overdue_equipment_is_still_busy(self):
        self.add_equipment()
        self.add(equipment_id="1", start_date=day(-5), due_date=day(-2))
        self.assertIn("зайнята", self.add(contract_no="2", equipment_id="1").text)
        self.post("/rentals/1/return")
        self.assertIn("створено", self.add(contract_no="2", equipment_id="1").text)
        self.assertIn("Поновити не можна", self.post("/rentals/1/reopen").text)

    def test_equipment_rules(self):
        self.assertIn("toast error", self.add_equipment(daily_price="nan").text)
        self.add_equipment(inventory_number="A1", status="maintenance")
        self.assertIn("інвентарним номером", self.add_equipment(inventory_number="A1").text)
        self.assertIn("на ремонті", self.add(equipment_id="1").text)
        self.assertIn("немає в каталозі", self.add(equipment_id="77").text)
        self.post("/equipment/1/edit", name="Екскаватор", daily_price="300", status="ready")
        self.add(equipment_id="1")
        self.assertIn("є договори", self.post("/equipment/1/delete").text)
        self.assertEqual(self.post("/equipment/1/delete", self.login("staff")).status_code, 403)

    def test_old_database_gets_new_columns(self):
        self.add()
        self.sql("ALTER TABLE rentals DROP COLUMN equipment_id")
        self.sql("DROP TABLE equipment")
        with self.app.app_context():
            init_db()
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/equipment").status_code, 200)

    def can_login(self, username, password):
        return "Вийти" in self.post("/login", self.app.test_client(), username=username, password=password).text

    def test_change_own_password(self):
        staff, elsewhere = self.login("staff"), self.login("staff")
        good = {"current": "long-password", "password": "another-password", "repeat": "another-password"}
        for bad in ({"current": "wrong"}, {"password": "short", "repeat": "short"}, {"repeat": "different-one"}):
            self.assertIn("toast error", self.post("/password", staff, **{**good, **bad}).text)
        self.assertTrue(self.can_login("staff", "long-password"))
        self.assertIn("Пароль змінено", self.post("/password", staff, **good).text)
        self.assertEqual(elsewhere.get("/").status_code, 302)
        self.assertFalse(self.can_login("staff", "long-password"))
        self.assertTrue(self.can_login("staff", "another-password"))
        self.assertTrue(self.can_login("admin", "long-password"))

    def test_admin_resets_password(self):
        staff, data = self.login("staff"), {"password": "another-password", "repeat": "another-password"}
        self.assertEqual(self.post("/users/1/password", staff, **data).status_code, 403)
        self.assertIn("змінено", self.post("/users/2/password", **data).text)
        self.assertEqual(staff.get("/").status_code, 302)
        self.assertTrue(self.can_login("staff", "another-password"))
        self.assertEqual(self.post("/users/99/password", **data).status_code, 404)
        self.post("/users/1/password", **data)  # власний пароль так не скинути
        self.assertTrue(self.can_login("admin", "long-password"))

    def test_backup_and_restore(self):
        self.add()
        self.assertIn("копію створено", self.post("/service/backup").text)
        name = next((self.path.parent / "backups").glob("*_manual.sqlite3")).name
        with closing(sqlite3.connect(self.path.parent / "backups" / name)) as old:  # копія старішої версії
            old.execute("ALTER TABLE rentals DROP COLUMN contract_data")
            old.execute("DELETE FROM auth_sessions")
            old.execute("INSERT INTO auth_sessions(token,user_id) VALUES('stale',2)")
            old.commit()
        self.post("/rentals/1/delete")
        page = self.post("/service/restore", backup_filename=name, confirmation="RESTORE")
        self.assertIn("Базу відновлено", page.text)
        self.assertEqual(self.client.get("/rentals/1/edit").status_code, 200)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM auth_sessions WHERE token='stale'"), [(0,)])
        self.assertEqual(self.client.get("/service/backups/..%5Ctest.sqlite3").status_code, 404)
        self.assertEqual(self.post("/service/restore", backup_filename="../test.sqlite3", confirmation="RESTORE").status_code, 404)

    def test_restore_keeps_expired_copy_until_used(self):
        folder = self.path.parent / "copies"
        config = self.path.parent / "config.json"
        config.write_text(json.dumps({"database": str(self.path), "backup_dir": str(folder), "data_dir": str(self.path.parent)}), encoding="utf-8")
        self.app.config["RENTAL_BACKUP_DIR"] = str(folder)
        self.add()
        self.post("/service/backup")  # копія без config.json
        name = next(folder.glob("*.sqlite3")).name
        os.utime(folder / name, (0, 86400 * 365))
        os.environ["RENTAL_CONFIG"] = str(config)
        self.addCleanup(os.environ.pop, "RENTAL_CONFIG")
        self.assertIn("Базу відновлено", self.post("/service/restore", backup_filename=name, confirmation="RESTORE").text)
        import logging
        logging.shutdown()

    def test_language_switch(self):
        self.add()
        response = self.post("/language", lang="en", next="/clients")
        self.assertEqual(response.request.path, "/clients")
        self.assertIn("Sign out", response.text)
        self.assertIn('lang="en"', response.text)
        self.assertIn("ДОГОВІР", self.document().upper())  # документи завжди українською
        for target in ("https://evil.example/", "//evil.example/", "/\\evil.example/"):
            self.assertEqual(self.post("/language", lang="en", next=target).request.path, "/")
        self.assertIn("Вийти", self.post("/language", lang="xx", next="/").text)

    def test_pages_open_in_every_language(self):
        self.add(start_date=day(-9), due_date=day(-2))
        for language in LANGUAGES:
            self.client.set_cookie("lang", language)
            for url in ("/", "/equipment", "/equipment/new", "/clients", "/service", "/users", "/password", "/rentals/new", "/rentals/1/edit"):
                self.assertEqual(self.client.get(url).status_code, 200, (language, url))

    def test_health(self):
        answer = self.app.test_client().get("/health").get_json()
        self.assertEqual((answer["app"], answer["pid"]), ("RentalDesk", os.getpid()))
        remote = self.app.test_client().get("/health", environ_base={"REMOTE_ADDR": "192.168.1.9"}).get_json()
        self.assertNotIn("pid", remote)


if __name__ == "__main__":
    unittest.main()
