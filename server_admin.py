"""Керування сервером RentalDesk без інтерфейсу: запуск, копії, оновлення, паролі.

Два режими:
* installed — програму встановлено install_server.ps1, сервер працює як завдання планувальника;
* local — сервер запускається просто з папки програми, права адміністратора не потрібні.
"""
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from werkzeug.security import generate_password_hash

from backup_db import backup
from rentaldesk.auth import MIN_PASSWORD
from rentaldesk.db import instance_id
from rentaldesk.i18n import DEFAULT, LANGUAGES, translate
from restore_db import restore

PROGRAM_DIR = Path(__file__).resolve().parent
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SERVER_TASK, BACKUP_TASK = "RentalDesk Server", "RentalDesk Daily Backup"
# Усе, з чого складається програма. Дані, налаштування і .venv сюди не входять.
PROGRAM_FOLDERS = ("rentaldesk", "templates", "static", "docs")
PROGRAM_FILES = ("app.py", "run_server.py", "backup_db.py", "restore_db.py", "server_admin.py", "server_manager.py", "demo_data.py",
                 "contract_template.md", "requirements.txt", "README.md", "RentalDesk-panel.cmd", "install_server.ps1", "update_server.ps1",
                 "restore_backup.ps1", "service_manager.ps1", "open_server_manager.ps1", "package_server.ps1")
REQUIRED_IN_PACKAGE = ("app.py", "run_server.py", "requirements.txt", "contract_template.md", "server_manager.py",
                       "server_admin.py", "rentaldesk/__init__.py", "rentaldesk/version.py", "templates/base.html", "static/style.css")


REPOSITORY = "https://api.github.com/repos/StasKrivoscheenko/rental-desk"  # звідси панель бере оновлення, гілка main
MAX_DOWNLOAD = 100_000_000


def parse_version(text):
    match = re.search(r'__version__ = "([^"]+)"', text)
    return match[1] if match else "?"


def read_version(folder):
    path = Path(folder) / "rentaldesk" / "version.py"
    return parse_version(path.read_text(encoding="utf-8")) if path.is_file() else "?"


def version_key(version):
    """2.10.0 новіша за 2.9.0, тому порівнюємо числа, а не рядки."""
    return tuple(int(number) for number in re.findall(r"\d+", version))


def device_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 80))  # адреса з документації: пакети не надсилаються, лише обирається мережа
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def port_is_free(port):
    with socket.socket() as probe:
        probe.settimeout(0.3)
        return probe.connect_ex(("127.0.0.1", port)) != 0


def create_local_config(path):
    """Налаштування для запуску з папки. Порт — перший вільний, щоб не зачепити іншу програму."""
    port = next((p for p in (5000, *range(5050, 5100)) if port_is_free(p)), 5050)
    config = {"mode": "local", "data_dir": str(PROGRAM_DIR), "database": str(PROGRAM_DIR / "rentals.sqlite3"),
              "backup_dir": str(PROGRAM_DIR / "backups"), "backup_retention_days": 30, "backup_enabled": False, "backup_time": "06:00",
              "auto_start": False, "bind_host": "127.0.0.1", "advertised_host": "127.0.0.1", "port": port,
              "language": DEFAULT, "secret_key": secrets.token_hex(32)}
    write_json(path, config)


def write_json(path, value):
    """Через тимчасовий файл: обірваний запис не зіпсує чинних налаштувань."""
    temp = Path(path).with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


class ServerAdmin:
    def __init__(self, config_path):
        self.config_path = Path(config_path).resolve()
        self.config = json.loads(self.config_path.read_text(encoding="utf-8-sig"))

    # --- загальне -----------------------------------------------------------------
    def t(self, text, **values):
        return translate(self.language, text, **values)

    @property
    def language(self):
        chosen = self.config.get("language", DEFAULT)
        return chosen if chosen in LANGUAGES else DEFAULT

    @property
    def local(self):
        return self.config.get("mode") == "local"

    @property
    def port(self):
        return int(self.config.get("port", 5000))

    @property
    def url(self):
        return f"http://{self.config.get('advertised_host') or '127.0.0.1'}:{self.port}"

    @property
    def local_url(self):
        return f"http://127.0.0.1:{self.port}"

    @property
    def lan_access(self):
        return self.config.get("bind_host", "0.0.0.0") != "127.0.0.1"

    @property
    def backup_dir(self):
        return Path(self.config["backup_dir"])

    @property
    def log_file(self):
        return Path(self.config["data_dir"]) / "logs" / "server.log"

    def save(self):
        write_json(self.config_path, self.config)

    # --- стан і запуск ------------------------------------------------------------
    def health(self):
        try:
            with urlopen(f"{self.local_url}/health", timeout=1.5) as response:
                answer = json.loads(response.read(4096))
        except (OSError, ValueError):
            return None
        ours = isinstance(answer, dict) and answer.get("instance") == instance_id(self.config["database"])
        return answer if ours else None

    def status(self):
        """running — наш сервер відповідає, foreign — порт зайняла інша програма, stopped — вільно."""
        answer = self.health()
        if answer:
            return "running", answer["version"]
        return ("stopped" if port_is_free(self.port) else "foreign"), None

    def wait_for(self, state, seconds=25):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self.status()[0] == state:
                return True
            time.sleep(0.3)
        return False

    def start(self):
        state = self.status()[0]
        if state == "running":
            return
        if state == "foreign":
            raise RuntimeError(self.t("Порт {port} зайнятий іншою програмою. Вкажіть інший порт у налаштуваннях.", port=self.port))
        if self.local:
            # Сервер має пережити закриття панелі, тому від неї нічого не успадковує.
            subprocess.Popen([self.python(), str(PROGRAM_DIR / "run_server.py"), "--config", str(self.config_path)], cwd=PROGRAM_DIR,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=NO_WINDOW | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        else:
            self.task("Enable")
            self.task("Start")
            if not self.config.get("auto_start"):
                self.task("Disable")
        if not self.wait_for("running"):
            raise RuntimeError(self.t("Сервер не відповів вчасно. Перегляньте журнал."))

    def stop(self):
        answer = self.health()
        if self.local:
            if answer and answer.get("pid"):
                os.kill(answer["pid"], 15)
        else:
            self.task("Stop")
        if answer and not self.wait_for("stopped", 15):
            raise RuntimeError(self.t("Не вдалося зупинити сервер."))

    def restart(self):
        self.stop()
        self.start()

    @staticmethod
    def python():
        """python.exe того ж середовища: панель може працювати через pythonw.exe."""
        console = Path(sys.executable).with_name("python.exe")
        return str(console if console.is_file() else sys.executable)

    def powershell(self, command):
        command = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='Stop'; " + command
        result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command], capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=60, creationflags=NO_WINDOW)
        if result.returncode:
            raise RuntimeError((result.stderr or result.stdout).strip()[:600])

    def task(self, action, name=SERVER_TASK):
        self.powershell(f"{action}-ScheduledTask -TaskName '{name}' | Out-Null")

    # --- налаштування ---------------------------------------------------------------
    def check_settings(self, host, port, backup_time):
        host = host.strip()
        if not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?", host):
            raise ValueError(self.t("Вкажіть IP-адресу або ім’я комп’ютера без http:// та порту."))
        if re.fullmatch(r"[0-9.]+", host):
            parts = host.split(".")
            if len(parts) != 4 or not all(p.isdigit() and int(p) <= 255 for p in parts):
                raise ValueError(self.t("IP-адреса має некоректний формат."))
        if not port.strip().isdecimal() or not 1 <= int(port) <= 65535:
            raise ValueError(self.t("Порт має бути числом від 1 до 65535."))
        if not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", backup_time.strip()):
            raise ValueError(self.t("Вкажіть час у форматі 24 години, наприклад 06:00."))
        return host, int(port), backup_time.strip()

    def apply_settings(self, host, port, backup_time, lan_access, auto_start, backup_enabled):
        host, port, backup_time = self.check_settings(host, port, backup_time)
        was_running, previous = self.status()[0] == "running", dict(self.config)
        if port != self.port and not port_is_free(port):
            raise ValueError(self.t("Порт {port} зайнятий іншою програмою. Вкажіть інший порт у налаштуваннях.", port=port))
        if was_running:
            self.stop()  # поки в налаштуваннях старий порт: інакше сервер не знайти
        self.config.update(advertised_host=host if lan_access else "127.0.0.1", port=port, bind_host="0.0.0.0" if lan_access else "127.0.0.1",
                           backup_time=backup_time, auto_start=auto_start, backup_enabled=backup_enabled)
        self.config["public_url"] = self.url
        try:
            if not self.local:
                self.configure_tasks()
            self.save()
        except Exception:
            self.config = previous
            raise
        finally:
            if was_running:
                self.start()
        return was_running

    def configure_tasks(self):
        quote = lambda value: str(value).replace("'", "''")
        switch = lambda on: "Enable" if on else "Disable"
        port, clock = self.port, self.config["backup_time"]
        firewall = (f"New-NetFirewallRule -DisplayName 'RentalDesk TCP {port}' -Direction Inbound -Action Allow -Protocol TCP "
                    f"-LocalPort {port} -Profile Domain,Private | Out-Null") if self.lan_access else ""
        self.powershell(f"""
{switch(self.config['auto_start'])}-ScheduledTask -TaskName '{SERVER_TASK}' | Out-Null
$principal=New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\\SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$action=New-ScheduledTaskAction -Execute '{quote(self.python())}' -Argument '"{quote(PROGRAM_DIR / "backup_db.py")}" --config "{quote(self.config_path)}"' -WorkingDirectory '{quote(PROGRAM_DIR)}'
$trigger=New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.Add([TimeSpan]::ParseExact('{clock}','hh\\:mm',[Globalization.CultureInfo]::InvariantCulture)))
$settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName '{BACKUP_TASK}' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Daily SQLite backup of RentalDesk' -Force | Out-Null
{switch(self.config['backup_enabled'])}-ScheduledTask -TaskName '{BACKUP_TASK}' | Out-Null
Get-NetFirewallRule -DisplayName 'RentalDesk TCP *' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
{firewall}
""")

    def set_language(self, language):
        self.config["language"] = language
        self.save()

    # --- копії ------------------------------------------------------------------------
    def backups(self):
        files = [(path, path.stat()) for path in self.backup_dir.glob("rentaldb_*.sqlite3")]
        return sorted(((path, stat.st_mtime, stat.st_size) for path, stat in files), key=lambda item: item[1], reverse=True)

    def create_backup(self, label="manual", prune=True):
        return backup(self.config_path, label, prune)

    def restore_backup(self, path):
        was_running = self.status()[0] == "running"
        safety_copy = self.create_backup("before_restore", prune=False) if Path(self.config["database"]).exists() else None
        if was_running:
            self.stop()
        try:
            restore(self.config_path, path)
        finally:
            if was_running:
                self.start()
        return safety_copy

    # --- користувачі --------------------------------------------------------------------
    def database(self):
        path = Path(self.config["database"])
        if not path.is_file():
            raise RuntimeError(self.t("Бази ще немає. Запустіть сервер і створіть адміністратора."))
        return closing(sqlite3.connect(path, timeout=20))

    def users(self):
        with self.database() as conn:
            return conn.execute("SELECT username,role,active FROM users ORDER BY role, username").fetchall()

    def reset_password(self, username, password, repeat):
        if len(password) < MIN_PASSWORD:
            raise ValueError(self.t("Новий пароль має містити щонайменше {n} символів.", n=MIN_PASSWORD))
        if password != repeat:
            raise ValueError(self.t("Нові паролі не збігаються."))
        with self.database() as conn:
            conn.execute("UPDATE users SET password_hash=?, active=1 WHERE username=?", (generate_password_hash(password), username))
            conn.execute("DELETE FROM auth_sessions WHERE user_id=(SELECT id FROM users WHERE username=?)", (username,))
            conn.commit()

    # --- оновлення ----------------------------------------------------------------------
    def open_package(self, source, workspace):
        """Папка з новою версією: сама вказана папка або вміст архіву, зокрема «Download ZIP» із GitHub."""
        source = Path(source)
        if source.is_file():
            target = Path(workspace) / "package"
            try:
                with zipfile.ZipFile(source) as archive:
                    if sum(item.file_size for item in archive.infolist()) > 200_000_000:
                        raise ValueError(self.t("Цей файл не схожий на пакет RentalDesk."))
                    for item in archive.infolist():
                        item.filename = item.filename.replace("\\", "/")  # Compress-Archive у Windows PowerShell пише «\»
                        archive.extract(item, target)
            except zipfile.BadZipFile:
                raise ValueError(self.t("Цей файл не схожий на пакет RentalDesk.")) from None
            source = target
        for folder in (source, *(child for child in source.iterdir() if child.is_dir())):
            if all((folder / name).is_file() for name in REQUIRED_IN_PACKAGE):
                return folder
        raise ValueError(self.t("Цей файл не схожий на пакет RentalDesk."))

    def package_version(self, source):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as workspace:
            return read_version(self.open_package(source, workspace))

    @staticmethod
    def copy_program(source, target):
        """Замінює файли програми. Папки замінюються цілком, щоб не лишалося файлів старої версії."""
        for name in PROGRAM_FOLDERS:
            if (source / name).is_dir():
                shutil.rmtree(target / name, ignore_errors=True)
                shutil.copytree(source / name, target / name, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        for name in PROGRAM_FILES:
            if (source / name).is_file():
                shutil.copy2(source / name, target / name)

    def install_requirements(self):
        result = subprocess.run([self.python(), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", str(PROGRAM_DIR / "requirements.txt")],
                                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, creationflags=NO_WINDOW)
        if result.returncode:
            raise RuntimeError(self.t("Не вдалося встановити залежності. Перевірте інтернет.") + "\n" + result.stderr.strip()[-400:])

    def update(self, source, progress=lambda text: None):
        """Копія бази → заміна файлів → перевірка запуску. Якщо щось пішло не так, повертає попередню версію."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as workspace:
            package = self.open_package(source, workspace)
            if package.resolve() == PROGRAM_DIR:
                raise ValueError(self.t("Це папка, з якої вже працює програма. Виберіть нову версію."))
            was_running = self.status()[0] == "running"
            requirements_changed = (package / "requirements.txt").read_bytes() != (PROGRAM_DIR / "requirements.txt").read_bytes()
            if Path(self.config["database"]).exists():
                progress(self.t("Зберігаю копію бази…"))
                safety_copy = self.create_backup("before_update", prune=False)
            else:
                safety_copy = None
            previous = Path(self.config["data_dir"]) / "previous-version"
            shutil.rmtree(previous, ignore_errors=True)
            previous.mkdir(parents=True)
            self.copy_program(PROGRAM_DIR, previous)
            self.stop()
            try:
                progress(self.t("Замінюю файли програми…"))
                self.copy_program(package, PROGRAM_DIR)
                if requirements_changed:
                    progress(self.t("Встановлюю залежності…"))
                    self.install_requirements()
                progress(self.t("Перевіряю запуск…"))
                self.start()
            except Exception as exc:
                progress(self.t("Повертаю попередню версію…"))
                self.stop()
                self.copy_program(previous, PROGRAM_DIR)
                if safety_copy:
                    restore(self.config_path, safety_copy)  # нова версія могла вже змінити схему бази
                if was_running:
                    self.start()
                raise RuntimeError(self.t("Нова версія не запустилася, тому попередню повернуто. Причина: {error}", error=exc)) from exc
            if not was_running:
                self.stop()
            return read_version(PROGRAM_DIR)

    def github(self, path, accept="application/vnd.github+json"):
        request = Request(REPOSITORY + path, headers={"Accept": accept, "User-Agent": "RentalDesk"})
        try:
            with urlopen(request, timeout=30) as response:
                data = response.read(MAX_DOWNLOAD + 1)
        except HTTPError as exc:
            raise RuntimeError(self.t("GitHub відхилив запит (код {code}). Спробуйте пізніше або оновіть програму з файлу.", code=exc.code)) from exc
        except OSError as exc:
            raise RuntimeError(self.t("Не вдалося зв’язатися з GitHub. Перевірте інтернет.")) from exc
        if len(data) > MAX_DOWNLOAD:
            raise ValueError(self.t("Цей файл не схожий на пакет RentalDesk."))
        return data

    def check_update(self):
        """(версія, коміт), якщо на GitHub новіша версія, інакше None. Коміт фіксує саме те, що побачить користувач."""
        commit = self.github("/commits/main", "application/vnd.github.sha").decode().strip()
        version = parse_version(self.github(f"/contents/rentaldesk/version.py?ref={commit}", "application/vnd.github.raw+json").decode("utf-8"))
        return (version, commit) if version_key(version) > version_key(read_version(PROGRAM_DIR)) else None

    def update_online(self, commit, progress=lambda text: None):
        progress(self.t("Завантажую нову версію…"))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as workspace:
            archive = Path(workspace) / "update.zip"
            archive.write_bytes(self.github(f"/zipball/{commit}"))
            return self.update(archive, progress)

    # --- журнал ---------------------------------------------------------------------------
    def log_tail(self, lines=300):
        if not self.log_file.is_file():
            return ""
        with open(self.log_file, "rb") as log:
            log.seek(max(0, self.log_file.stat().st_size - 100_000))
            return "\n".join(log.read().decode("utf-8", "replace").splitlines()[-lines:])
