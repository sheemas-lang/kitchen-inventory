"""Flag items whose usable stock is at or below the reorder level."""

from datetime import date

from kitchen.inventory import is_low, usable_stock
from kitchen.validate import D, fmt_qty


def identify_low_stock(conn, today: date) -> list[dict]:
    items = conn.execute(
        "SELECT * FROM items ORDER BY item_name COLLATE NOCASE"
    ).fetchall()
    flagged = []
    for item in items:
        usable = usable_stock(conn, item["item_id"], today)
        reorder = D(item["reorder_level"])
        if not is_low(usable, reorder):
            continue
        gap = reorder - usable
        if gap == 0:
            note = "At the reorder level"
        else:
            note = f"Short by {fmt_qty(gap)} {item['unit']}"
        flagged.append(
            {
                "item_id": item["item_id"],
                "item_name": item["item_name"],
                "unit": item["unit"],
                "usable": usable,
                "reorder_level": reorder,
                "shortfall": gap,
                "note": note,
            }
        )
    flagged.sort(key=lambda item: (-item["shortfall"], item["item_name"].lower()))
    return flagged
