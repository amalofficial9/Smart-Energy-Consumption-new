"""Small database layer that works with SQLite and MySQL.

Queries are written with ? placeholders; they are converted for MySQL.
"""
import sqlite3
from datetime import date, datetime
from pathlib import Path

from flask import current_app, g

BASE_DIR = Path(__file__).resolve().parent

# Sample slabs only. They are NOT an official electricity board tariff.
SAMPLE_TARIFFS = [(0, 100, 4.0), (100, 200, 5.5), (200, 300, 7.0), (300, None, 8.5)]


def _connect():
    cfg = current_app.config
    if cfg["DB_ENGINE"] == "mysql":
        import pymysql
        return pymysql.connect(host=cfg["MYSQL_HOST"], port=cfg["MYSQL_PORT"],
                               user=cfg["MYSQL_USER"], password=cfg["MYSQL_PASSWORD"],
                               database=cfg["MYSQL_DATABASE"], charset="utf8mb4",
                               cursorclass=pymysql.cursors.DictCursor)
    Path(cfg["SQLITE_PATH"]).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(cfg["SQLITE_PATH"])
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db():
    if "db" not in g:
        g.db = _connect()
    return g.db


def close_db(_error=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _run(sql, params=()):
    if current_app.config["DB_ENGINE"] == "mysql":
        sql = sql.replace("?", "%s")
    cur = get_db().cursor()
    cur.execute(sql, tuple(params))
    return cur


def _clean(row):
    """Return a plain dict with dates as text, the same for both databases."""
    out = dict(row)
    for key, value in out.items():
        if isinstance(value, datetime):
            out[key] = value.strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(value, date):
            out[key] = value.isoformat()
    return out


def query(sql, params=()):
    cur = _run(sql, params)
    rows = [_clean(r) for r in cur.fetchall()]
    cur.close()
    return rows


def query_one(sql, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql, params=(), commit=True):
    cur = _run(sql, params)
    new_id = cur.lastrowid
    cur.close()
    if commit:
        get_db().commit()
    return new_id


def commit():
    get_db().commit()


def init_db():
    """Create missing tables and add the sample tariff slabs."""
    mysql = current_app.config["DB_ENGINE"] == "mysql"
    schema = (BASE_DIR / ("schema_mysql.sql" if mysql else "schema.sql")).read_text()
    for statement in schema.split(";"):
        if statement.strip():
            execute(statement, commit=False)
    if not query_one("SELECT tariff_id FROM tariffs LIMIT 1"):
        for low, high, rate in SAMPLE_TARIFFS:
            execute("INSERT INTO tariffs (min_units, max_units, rate_per_unit) VALUES (?, ?, ?)",
                    (low, high, rate), commit=False)
    commit()
