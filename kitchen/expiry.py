"""Expiry monitoring: mark batches expired or near expiry, earliest first."""

from datetime import date

from kitchen.validate import D


EXPIRED = "expired"
NEAR_EXPIRY = "near_expiry"
IN_DATE = "in_date"


def days_until(expiry: date, today: date) -> int:
    return (expiry - today).days


def days_label(days_left: int) -> str:
    if days_left < 0:
        days = abs(days_left)
        unit = "day" if days == 1 else "days"
        return f"Expired {days} {unit} ago"
    if days_left == 0:
        return "Expires today"
    if days_left == 1:
        return "1 day left"
    return f"{days_left} days left"


def classify_batch(expiry: date, today: date, threshold: int) -> tuple[int, str]:
    """days left = expiry date - today. Negative is expired; up to the threshold is near expiry."""
    days_left = days_until(expiry, today)
    if days_left < 0:
        return days_left, EXPIRED
    if days_left <= threshold:
        return days_left, NEAR_EXPIRY
    return days_left, IN_DATE


def monitor_expiry(conn, today: date, threshold: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT b.batch_id, b.item_id, b.quantity, b.purchase_date, b.expiry_date,
               i.item_name, i.unit
        FROM stock_batches b
        JOIN items i ON i.item_id = b.item_id
        WHERE b.quantity > 0
        """
    ).fetchall()
    marked = []
    for row in rows:
        expires = date.fromisoformat(row["expiry_date"])
        days_left, status = classify_batch(expires, today, threshold)
        if status == IN_DATE:
            continue
        marked.append(
            {
                "batch_id": row["batch_id"],
                "item_id": row["item_id"],
                "item_name": row["item_name"],
                "unit": row["unit"],
                "quantity": D(row["quantity"]),
                "purchase_date": row["purchase_date"],
                "expiry_date": row["expiry_date"],
                "days_left": days_left,
                "status": status,
                "days_label": days_label(days_left),
            }
        )
    marked.sort(key=lambda batch: (batch["days_left"], batch["item_name"].lower(), batch["batch_id"]))
    return marked
