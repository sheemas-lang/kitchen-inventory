"""Record what the kitchen used, taking the earliest expiry first."""

from datetime import date

from kitchen.inventory import get_item, usable_stock
from kitchen.validate import D, InputError, fmt_qty, parse_date, parse_quantity


def record_consumption(conn, item_id: int, quantity, consumption_date, today: date) -> None:
    """Reject a quantity above usable stock, then deduct earliest-expiry batches first."""
    item = get_item(conn, item_id)
    if item is None:
        raise InputError("That ingredient is not in the inventory.")
    qty_used = parse_quantity(quantity, "Quantity used")
    used_on = parse_date(consumption_date, "Consumption date")
    if used_on > today:
        raise InputError("Consumption date cannot be in the future.")

    usable = usable_stock(conn, item_id, today)
    if qty_used > usable:
        raise InputError(
            f"Only {fmt_qty(usable)} {item['unit']} can be used. "
            "The entry was rejected and the stock was not changed."
        )

    remaining = qty_used
    batches = conn.execute(
        """
        SELECT batch_id, quantity FROM stock_batches
        WHERE item_id = ? AND quantity > 0 AND expiry_date >= ?
        ORDER BY expiry_date ASC, batch_id ASC
        """,
        (item_id, today.isoformat()),
    ).fetchall()
    try:
        for batch in batches:
            if remaining <= 0:
                break
            available = D(batch["quantity"])
            take = available if available < remaining else remaining
            conn.execute(
                "UPDATE stock_batches SET quantity = ? WHERE batch_id = ?",
                (float(available - take), batch["batch_id"]),
            )
            remaining -= take
        if remaining > 0:
            raise InputError("The stock changed before it could be updated. The entry was rejected.")
        conn.execute(
            """
            INSERT INTO consumption_records (item_id, quantity_used, consumption_date)
            VALUES (?, ?, ?)
            """,
            (item_id, float(qty_used), used_on.isoformat()),
        )
        conn.commit()
    except InputError:
        conn.rollback()
        raise
