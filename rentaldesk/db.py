"""Підключення до SQLite та схема бази."""
import hashlib
import sqlite3
from pathlib import Path

from flask import current_app, g


def db_path():
    return Path(current_app.config["RENTAL_DB"])


def instance_id(path):
    """Відрізняє цей сервер від іншої копії RentalDesk на тому ж комп’ютері."""
    return hashlib.sha256(str(Path(path).resolve()).casefold().encode()).hexdigest()[:12]


def db():
    if "db" not in g:
        db_path().parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(db_path(), timeout=20)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db():
    db().execute("PRAGMA journal_mode = WAL")
    db().executescript("""
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE,
          password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'staff',
          active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS auth_sessions (
          token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          close_after TEXT
        );
        CREATE TABLE IF NOT EXISTS rentals (
          id INTEGER PRIMARY KEY, contract_no TEXT NOT NULL UNIQUE,
          customer_name TEXT NOT NULL, customer_phone TEXT DEFAULT '',
          equipment TEXT NOT NULL, price REAL NOT NULL,
          start_date TEXT NOT NULL, due_date TEXT NOT NULL,
          notes TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'active',
          returned_at TEXT, created_by INTEGER REFERENCES users(id),
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS equipment (
          id INTEGER PRIMARY KEY, name TEXT NOT NULL,
          type TEXT NOT NULL DEFAULT '', brand TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '',
          year TEXT NOT NULL DEFAULT '', serial_number TEXT NOT NULL DEFAULT '', inventory_number TEXT NOT NULL DEFAULT '',
          condition TEXT NOT NULL DEFAULT '', condition_detailed TEXT NOT NULL DEFAULT '', configuration TEXT NOT NULL DEFAULT '',
          notes TEXT NOT NULL DEFAULT '', value REAL NOT NULL DEFAULT 0, daily_price REAL NOT NULL,
          status TEXT NOT NULL DEFAULT 'ready', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE UNIQUE INDEX IF NOT EXISTS equipment_inventory ON equipment(inventory_number) WHERE inventory_number<>'';
    """)
    columns = {r[1] for r in db().execute("PRAGMA table_info(rentals)")}
    if "contract_data" not in columns:
        db().execute("ALTER TABLE rentals ADD COLUMN contract_data TEXT NOT NULL DEFAULT '{}'")
    if "equipment_id" not in columns:
        db().execute("ALTER TABLE rentals ADD COLUMN equipment_id INTEGER REFERENCES equipment(id)")
    db().commit()
