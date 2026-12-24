"""Точка входу: `python app.py` для локального запуску, `from app import app` для сервера."""
import os

from rentaldesk import create_app
from rentaldesk.db import init_db

app = create_app()

__all__ = ["app", "init_db"]


if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")), debug=False)
