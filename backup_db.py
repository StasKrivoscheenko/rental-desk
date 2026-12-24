"""Consistent SQLite online backup with integrity check and retention."""
import argparse
from contextlib import closing, contextmanager
import json
import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path


def copy_database(source, target_dir, label=None):
    """Make a verified copy of a live SQLite database and return its path."""
    if not Path(source).exists():
        raise FileNotFoundError(f"Database not found: {source}")
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S")
    suffix = f"_{label}" if label else ""
    final = target_dir / f"rentaldb_{stamp}{suffix}.sqlite3"
    temp = target_dir / f".{final.name}.tmp"
    try:
        with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(temp)) as dst:
            src.backup(dst)
            check = dst.execute("PRAGMA integrity_check").fetchone()[0]
            if check != "ok":
                raise RuntimeError(f"Backup integrity check failed: {check}")
        temp.replace(final)
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    return final


@contextmanager
def backup_log(log_dir):
    """Open the log for one backup only: the control panel is long-lived and must not hold the file."""
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_dir / "backup.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log = logging.getLogger("rentaldesk.backup")
    log.setLevel(logging.INFO)
    log.addHandler(handler)
    try:
        yield log
    finally:
        log.removeHandler(handler)
        handler.close()


def backup(config_path, label=None, prune=True):
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    target_dir = Path(config["backup_dir"])
    with backup_log(Path(config["data_dir"]) / "logs") as log:
        try:
            final = copy_database(config["database"], target_dir, label)
        except Exception:
            log.exception("Backup failed")
            raise
        if prune:
            remove_expired(target_dir, final, int(config.get("backup_retention_days", 30)))
        log.info("Backup completed: %s", final)
    return final


def remove_expired(target_dir, final, keep_days):
    cutoff = datetime.now(timezone.utc) - timedelta(days=keep_days)
    for old in target_dir.glob("rentaldb_*.sqlite3"):
        if old == final:
            continue
        modified = datetime.fromtimestamp(old.stat().st_mtime, timezone.utc)
        if modified < cutoff:
            old.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--label", choices=("manual", "before_restore", "before_update"))
    parser.add_argument("--no-prune", action="store_true", help="keep expired copies")
    args = parser.parse_args()
    print("Backup completed:", backup(args.config, args.label, prune=not args.no_prune))
