"""Sample kitchen so the alerts and the report's purchase example are visible."""

from datetime import date, timedelta

from kitchen.consumption import record_consumption
from kitchen.inventory import add_batch, add_item


def clear_all(conn) -> None:
    conn.execute("DELETE FROM purchase_plans")
    conn.execute("DELETE FROM consumption_records")
    conn.execute("DELETE FROM stock_batches")
    conn.execute("DELETE FROM items")
    conn.commit()


def seed_demo(conn, today: date | None = None) -> None:
    """Load a small kitchen. Rice matches the report example: 30 used, stock 10, buy 11."""
    today = today or date.today()
    rice = add_item(
        conn, "Rice", "kg", "5", "40",
        today - timedelta(days=12), today + timedelta(days=90),
    )
    onions = add_item(
        conn, "Onions", "kg", "5", "55",
        today - timedelta(days=6), today + timedelta(days=20),
    )
    for days_ago in range(9, -1, -1):
        used_on = today - timedelta(days=days_ago)
        record_consumption(conn, rice, "3", used_on, today)
        record_consumption(conn, onions, "3", used_on, today)

    add_item(
        conn, "Milk", "L", "10", "8",
        today - timedelta(days=2), today + timedelta(days=2),
    )
    tomatoes = add_item(
        conn, "Tomatoes", "kg", "6", "3",
        today - timedelta(days=8), today - timedelta(days=1),
    )
    add_batch(
        conn, tomatoes, "6",
        today - timedelta(days=1), today + timedelta(days=12),
    )
    oil = add_item(
        conn, "Cooking oil", "L", "3", "2",
        today - timedelta(days=4), today + timedelta(days=1),
    )
    add_batch(
        conn, oil, "6",
        today - timedelta(days=4), today + timedelta(days=20),
    )
    add_item(
        conn, "Salt", "kg", "2", "4",
        today - timedelta(days=30), today + timedelta(days=400),
    )
    add_item(
        conn, "Sugar", "kg", "2", "8",
        today - timedelta(days=3), today + timedelta(days=10),
    )
