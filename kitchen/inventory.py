"""Inventory management: ingredients and their stock batches."""

import sqlite3
from datetime import date

from kitchen.expiry import classify_batch, days_label
from kitchen.validate import D, InputError, check_dates, clean_text, fmt_qty, parse_date, parse_quantity


def count_items(conn) -> int:
    return conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"]


def usable_stock(conn, item_id: int, today: date):
    """Quantity that has not expired. Expired food is left out because it cannot be used."""
    rows = conn.execute(
        """
        SELECT quantity FROM stock_batches
        WHERE item_id = ? AND expiry_date >= ?
        """,
        (item_id, today.isoformat()),
    ).fetchall()
    total = D(0)
    for row in rows:
        quantity = D(row["quantity"])
        if quantity > 0:
            total += quantity
    return total


def is_low(usable, reorder) -> bool:
    return D(usable) <= D(reorder)


def _item_id_by_name(conn, name: str):
    row = conn.execute(
        "SELECT item_id FROM items WHERE item_name = ? COLLATE NOCASE",
        (name,),
    ).fetchone()
    return None if row is None else row["item_id"]


def add_item(conn, name, unit, reorder_level, quantity, purchase_date, expiry_date) -> int:
    name = clean_text(name, "Ingredient name")
    unit = clean_text(unit, "Unit", max_length=20)
    reorder = parse_quantity(reorder_level, "Reorder level", allow_zero=True)
    qty = parse_quantity(quantity, "Quantity")
    purchased = parse_date(purchase_date, "Purchase date")
    expires = parse_date(expiry_date, "Expiry date")
    check_dates(purchased, expires)
    if _item_id_by_name(conn, name) is not None:
        raise InputError(
            "This ingredient is already in the inventory. Open it and add a stock batch."
        )
    try:
        cursor = conn.execute(
            "INSERT INTO items (item_name, unit, reorder_level) VALUES (?, ?, ?)",
            (name, unit, float(reorder)),
        )
        item_id = cursor.lastrowid
        conn.execute(
            """
            INSERT INTO stock_batches (item_id, quantity, purchase_date, expiry_date)
            VALUES (?, ?, ?, ?)
            """,
            (item_id, float(qty), purchased.isoformat(), expires.isoformat()),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise InputError(
            "This ingredient is already in the inventory. Open it and add a stock batch."
        ) from exc
    return item_id


def update_item(conn, item_id: int, name, unit, reorder_level) -> None:
    name = clean_text(name, "Ingredient name")
    unit = clean_text(unit, "Unit", max_length=20)
    reorder = parse_quantity(reorder_level, "Reorder level", allow_zero=True)
    other = _item_id_by_name(conn, name)
    if other is not None and other != item_id:
        raise InputError("Another ingredient already uses that name.")
    if get_item(conn, item_id) is None:
        raise InputError("That ingredient is not in the inventory.")
    conn.execute(
        "UPDATE items SET item_name = ?, unit = ?, reorder_level = ? WHERE item_id = ?",
        (name, unit, float(reorder), item_id),
    )
    conn.commit()


def delete_item(conn, item_id: int) -> None:
    conn.execute("DELETE FROM items WHERE item_id = ?", (item_id,))
    conn.commit()


def add_batch(conn, item_id: int, quantity, purchase_date, expiry_date) -> int:
    if get_item(conn, item_id) is None:
        raise InputError("That ingredient is not in the inventory.")
    qty = parse_quantity(quantity, "Quantity")
    purchased = parse_date(purchase_date, "Purchase date")
    expires = parse_date(expiry_date, "Expiry date")
    check_dates(purchased, expires)
    cursor = conn.execute(
        """
        INSERT INTO stock_batches (item_id, quantity, purchase_date, expiry_date)
        VALUES (?, ?, ?, ?)
        """,
        (item_id, float(qty), purchased.isoformat(), expires.isoformat()),
    )
    conn.commit()
    return cursor.lastrowid


def update_batch(conn, batch_id: int, quantity, purchase_date, expiry_date) -> None:
    qty = parse_quantity(quantity, "Quantity", allow_zero=True)
    purchased = parse_date(purchase_date, "Purchase date")
    expires = parse_date(expiry_date, "Expiry date")
    check_dates(purchased, expires)
    row = conn.execute(
        "SELECT batch_id FROM stock_batches WHERE batch_id = ?",
        (batch_id,),
    ).fetchone()
    if row is None:
        raise InputError("That stock batch was not found.")
    conn.execute(
        """
        UPDATE stock_batches
        SET quantity = ?, purchase_date = ?, expiry_date = ?
        WHERE batch_id = ?
        """,
        (float(qty), purchased.isoformat(), expires.isoformat(), batch_id),
    )
    conn.commit()


def delete_batch(conn, batch_id: int) -> None:
    conn.execute("DELETE FROM stock_batches WHERE batch_id = ?", (batch_id,))
    conn.commit()


def get_item(conn, item_id: int):
    row = conn.execute("SELECT * FROM items WHERE item_id = ?", (item_id,)).fetchone()
    if row is None:
        return None
    return {
        "item_id": row["item_id"],
        "item_name": row["item_name"],
        "unit": row["unit"],
        "reorder_level": D(row["reorder_level"]),
    }


def get_batch(conn, batch_id: int):
    row = conn.execute(
        """
        SELECT b.*, i.item_name, i.unit
        FROM stock_batches b
        JOIN items i ON i.item_id = b.item_id
        WHERE b.batch_id = ?
        """,
        (batch_id,),
    ).fetchone()
    if row is None:
        return None
    return {
        "batch_id": row["batch_id"],
        "item_id": row["item_id"],
        "item_name": row["item_name"],
        "unit": row["unit"],
        "quantity": D(row["quantity"]),
        "purchase_date": row["purchase_date"],
        "expiry_date": row["expiry_date"],
    }


def list_batches(conn, item_id: int, today: date, threshold: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT * FROM stock_batches
        WHERE item_id = ?
        ORDER BY expiry_date, batch_id
        """,
        (item_id,),
    ).fetchall()
    batches = []
    for row in rows:
        expires = date.fromisoformat(row["expiry_date"])
        days, status = classify_batch(expires, today, threshold)
        quantity = D(row["quantity"])
        batches.append(
            {
                "batch_id": row["batch_id"],
                "item_id": item_id,
                "quantity": quantity,
                "purchase_date": row["purchase_date"],
                "expiry_date": row["expiry_date"],
                "days_left": days,
                "status": status if quantity > 0 else "empty",
                "days_label": days_label(days),
            }
        )
    return batches


def list_inventory(conn, today: date, threshold: int) -> list[dict]:
    items = conn.execute(
        "SELECT * FROM items ORDER BY item_name COLLATE NOCASE"
    ).fetchall()
    inventory = []
    for item in items:
        batches = list_batches(conn, item["item_id"], today, threshold)
        usable = D(0)
        on_shelf = D(0)
        nearest = None
        badges = []
        has_expired = False
        has_near = False
        for batch in batches:
            if batch["quantity"] <= 0:
                continue
            on_shelf += batch["quantity"]
            if nearest is None or batch["expiry_date"] < nearest["expiry_date"]:
                nearest = batch
            if batch["status"] == "expired":
                has_expired = True
            elif batch["status"] == "near_expiry":
                has_near = True
                usable += batch["quantity"]
            elif batch["status"] == "in_date":
                usable += batch["quantity"]
        reorder = D(item["reorder_level"])
        low = is_low(usable, reorder)
        if has_expired:
            badges.append("Expired")
        if has_near:
            badges.append("Use soon")
        if low:
            badges.append("Low")
        if not badges:
            badges.append("OK")
        inventory.append(
            {
                "item_id": item["item_id"],
                "item_name": item["item_name"],
                "unit": item["unit"],
                "reorder_level": reorder,
                "usable": usable,
                "on_shelf": on_shelf,
                "low": low,
                "badges": badges,
                "nearest_expiry": None if nearest is None else nearest["expiry_date"],
                "nearest_label": None if nearest is None else nearest["days_label"],
                "usable_text": f"{fmt_qty(usable)} {item['unit']}",
            }
        )
    return inventory


def recent_consumption(conn, item_id: int, limit: int = 8) -> list[dict]:
    rows = conn.execute(
        """
        SELECT * FROM consumption_records
        WHERE item_id = ?
        ORDER BY consumption_date DESC, record_id DESC
        LIMIT ?
        """,
        (item_id, limit),
    ).fetchall()
    return [
        {
            "record_id": row["record_id"],
            "quantity_used": D(row["quantity_used"]),
            "consumption_date": row["consumption_date"],
        }
        for row in rows
    ]
