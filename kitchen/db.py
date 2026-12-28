"""SQLite storage for items, batches, consumption, and purchase plans."""

import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    item_id INTEGER PRIMARY KEY,
    item_name TEXT NOT NULL COLLATE NOCASE,
    unit TEXT NOT NULL,
    reorder_level REAL NOT NULL CHECK (reorder_level >= 0)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_items_name ON items(item_name);

CREATE TABLE IF NOT EXISTS stock_batches (
    batch_id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(item_id) ON DELETE CASCADE,
    quantity REAL NOT NULL CHECK (quantity >= 0),
    purchase_date TEXT NOT NULL,
    expiry_date TEXT NOT NULL,
    CHECK (expiry_date >= purchase_date)
);

CREATE INDEX IF NOT EXISTS idx_batches_item ON stock_batches(item_id);

CREATE TABLE IF NOT EXISTS consumption_records (
    record_id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(item_id) ON DELETE CASCADE,
    quantity_used REAL NOT NULL CHECK (quantity_used > 0),
    consumption_date TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_consumption_item
    ON consumption_records(item_id, consumption_date);

CREATE TABLE IF NOT EXISTS purchase_plans (
    plan_id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(item_id) ON DELETE CASCADE,
    estimated_requirement REAL NOT NULL,
    suggested_quantity REAL NOT NULL,
    plan_date TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_plans_item ON purchase_plans(item_id);

CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    expiry_threshold_days INTEGER NOT NULL,
    lookback_days INTEGER NOT NULL,
    planning_days INTEGER NOT NULL
);
"""


def connect(path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.execute(
        """
        INSERT OR IGNORE INTO settings (
            id, expiry_threshold_days, lookback_days, planning_days
        ) VALUES (1, 3, 10, 7)
        """
    )
    conn.commit()


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exception=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def get_settings(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
    return {
        "expiry_threshold_days": row["expiry_threshold_days"],
        "lookback_days": row["lookback_days"],
        "planning_days": row["planning_days"],
    }


def update_settings(conn, threshold: int, lookback: int, planning: int) -> None:
    conn.execute(
        """
        UPDATE settings
        SET expiry_threshold_days = ?, lookback_days = ?, planning_days = ?
        WHERE id = 1
        """,
        (threshold, lookback, planning),
    )
    conn.commit()
