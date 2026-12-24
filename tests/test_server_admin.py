"""Панель сервера: справжній запуск, копії, оновлення й відкат у тимчасовій копії програми."""
import json
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import threading
import zipfile
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import server_admin
from server_admin import ServerAdmin, create_local_config


class ServerAdminTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.temp = Path(folder.name).resolve()
        self.program = self.temp / "program"
        self.program.mkdir()
        ServerAdmin.copy_program(ROOT, self.program)
        original = server_admin.PROGRAM_DIR
        server_admin.PROGRAM_DIR = self.program
        self.addCleanup(setattr, server_admin, "PROGRAM_DIR", original)
        create_local_config(self.program / "config.json")
        self.admin = ServerAdmin(self.program / "config.json")
        with socket.socket() as probe:  # власний порт, щоб тести могли йти паралельно
            probe.bind(("127.0.0.1", 0))
            self.admin.config["port"] = probe.getsockname()[1]
        self.admin.save()
        self.addCleanup(self.admin.stop)

    def package(self, name, version, broken=False, folder="rental-desk-main/"):
        source = self.temp / name
        source.mkdir()
        ServerAdmin.copy_program(ROOT, source)
        (source / "rentaldesk" / "version.py").write_text(f'__version__ = "{version}"\n', encoding="utf-8")
        if broken:
            (source / "app.py").write_text("raise SystemExit(1)\n", encoding="utf-8")
        archive = self.temp / f"{name}.zip"
        with zipfile.ZipFile(archive, "w") as target:
            for path in source.rglob("*"):
                if path.is_file():
                    target.write(path, folder + path.relative_to(source).as_posix())
        return archive

    def sql(self, query):
        with closing(sqlite3.connect(self.admin.config["database"])) as conn:
            rows = conn.execute(query).fetchall()
            conn.commit()
            return rows

    def test_whole_life_cycle(self):
        admin = self.admin
        self.assertEqual(admin.status()[0], "stopped")
        admin.start()
        self.assertEqual(admin.status()[0], "running")
        first = admin.health()["pid"]
        admin.start()  # повторний запуск нічого не ламає
        self.assertEqual(admin.health()["pid"], first)
        admin.restart()
        self.assertNotEqual(admin.health()["pid"], first)

        self.sql("INSERT INTO users(username,password_hash,role) VALUES('admin','x','admin')")
        copy = admin.create_backup()
        self.assertTrue(copy.name.endswith("_manual.sqlite3"))
        admin.reset_password("admin", "brand-new-password", "brand-new-password")
        self.assertNotEqual(self.sql("SELECT password_hash FROM users"), [("x",)])
        with self.assertRaises(ValueError):
            admin.reset_password("admin", "short", "short")
        self.sql("INSERT INTO auth_sessions(token,user_id) VALUES('old',1)")
        admin.restore_backup(copy)
        self.assertEqual(self.sql("SELECT password_hash FROM users"), [("x",)])
        self.assertEqual(self.sql("SELECT * FROM auth_sessions"), [])
        self.assertEqual(admin.status()[0], "running")

    def test_update(self):
        admin = self.admin
        admin.start()
        self.sql("INSERT INTO users(username,password_hash,role) VALUES('admin','x','admin')")
        # Файли старої версії зникають, дані лишаються.
        (self.program / "templates" / "obsolete.html").write_text("x", encoding="utf-8")
        good = self.package("good", "9.1.0")
        self.assertEqual(admin.package_version(good), "9.1.0")
        self.assertEqual(admin.update(good), "9.1.0")
        self.assertEqual(admin.status(), ("running", "9.1.0"))
        self.assertFalse((self.program / "templates" / "obsolete.html").exists())
        self.assertEqual(self.sql("SELECT username FROM users"), [("admin",)])

    def fake_github(self, version, archive):
        """Локальний сервер із відповідями, які дає GitHub API."""
        routes = {"/commits/main": b"abc123", "/contents/rentaldesk/version.py?ref=abc123": f'__version__ = "{version}"\n'.encode(),
                  "/zipball/abc123": archive.read_bytes() if archive else None}

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = routes.get(self.path)
                self.send_response(200 if body else 404)
                self.end_headers()
                self.wfile.write(body or b"")

            def log_message(self, *args):
                pass
        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(setattr, server_admin, "REPOSITORY", server_admin.REPOSITORY)
        server_admin.REPOSITORY = f"http://127.0.0.1:{server.server_port}"

    def test_online_update(self):
        admin = self.admin
        admin.start()
        self.sql("INSERT INTO users(username,password_hash,role) VALUES('admin','x','admin')")
        self.fake_github("9.10.0", self.package("online", "9.10.0", folder="Owner-rental-desk-abc123/"))
        version, commit = admin.check_update()
        self.assertEqual(version, "9.10.0")
        self.assertEqual(admin.update_online(commit), "9.10.0")
        self.assertEqual(admin.status(), ("running", "9.10.0"))
        self.assertEqual(self.sql("SELECT username FROM users"), [("admin",)])
        self.assertTrue(any("before_update" in path.name for path, *_ in admin.backups()))
        self.assertIsNone(admin.check_update())  # та сама версія вже встановлена

    def test_online_check_without_update(self):
        self.fake_github("1.99.0", None)
        self.assertIsNone(self.admin.check_update())  # старішу версію не пропонуємо
        with self.assertRaisesRegex(RuntimeError, "404"):
            self.admin.update_online("abc123")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            server_admin.REPOSITORY = f"http://127.0.0.1:{probe.getsockname()[1]}"
        with self.assertRaisesRegex(RuntimeError, "інтернет"):
            self.admin.check_update()
        self.assertEqual(server_admin.read_version(self.program), server_admin.read_version(ROOT))

    def test_broken_update_is_rolled_back(self):
        admin, version = self.admin, server_admin.read_version(ROOT)
        admin.start()
        self.sql("INSERT INTO users(username,password_hash,role) VALUES('admin','x','admin')")
        admin.wait_for = lambda state, seconds=25, real=admin.wait_for: real(state, min(seconds, 8))
        with self.assertRaisesRegex(RuntimeError, "попередню повернуто"):
            admin.update(self.package("bad", "9.2.0", broken=True))
        self.assertEqual(admin.status(), ("running", version))
        self.assertEqual(self.sql("SELECT username FROM users"), [("admin",)])
        admin.stop()
        self.assertEqual(admin.status()[0], "stopped")

    def test_another_program_on_the_port(self):
        server = subprocess.Popen([sys.executable, "-m", "http.server", str(self.admin.port), "--bind", "127.0.0.1"], cwd=self.temp,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(server.wait)
        self.addCleanup(server.kill)
        self.assertTrue(self.admin.wait_for("foreign", 10))
        with self.assertRaisesRegex(RuntimeError, "зайнятий"):
            self.admin.start()
        self.admin.stop()  # чужу програму не чіпаємо
        self.assertIsNone(server.poll())

    def test_settings(self):
        for host, port, clock in (("http://x", "5000", "06:00"), ("300.1.1.1", "5000", "06:00"), ("pc", "0", "06:00"), ("pc", "99999", "06:00"), ("pc", "5000", "24:00")):
            with self.assertRaises(ValueError, msg=(host, port, clock)):
                self.admin.check_settings(host, port, clock)
        self.admin.apply_settings("192.168.1.5", "5987", "07:30", True, False, False)
        saved = json.loads((self.program / "config.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["port"], saved["bind_host"], saved["public_url"]), (5987, "0.0.0.0", "http://192.168.1.5:5987"))

    def test_rejects_foreign_archives(self):
        archive = self.temp / "photos.zip"
        with zipfile.ZipFile(archive, "w") as target:
            target.writestr("../../evil.txt", "x")
        text = self.temp / "text.zip"
        text.write_text("not a zip", encoding="utf-8")
        for path in (archive, text):
            with self.assertRaisesRegex(ValueError, "не схожий"):
                self.admin.update(path)
        self.assertFalse((self.temp.parent / "evil.txt").exists())


if __name__ == "__main__":
    unittest.main()
