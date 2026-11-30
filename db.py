"""Small SQLite helper: one connection per request."""

import sqlite3
from pathlib import Path

from flask import current_app, g


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_app(app):
    """Create the tables (if missing) and close connections after each request."""
    app.teardown_appcontext(close_db)
    schema = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    with app.app_context():
        conn = get_db()
        conn.executescript(schema)
        conn.commit()
