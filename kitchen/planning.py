"""Estimate what to buy from consumption in the look-back period."""

from datetime import date, timedelta

from kitchen.inventory import usable_stock
from kitchen.validate import D


def lookback_start(today: date, lookback_days: int) -> date:
    """First date included in the look-back window (today counts as one of the days)."""
    return today - timedelta(days=lookback_days - 1)


def build_plan(conn, today: date, lookback_days: int, planning_days: int) -> list[dict]:
    """
    average daily use = total consumed in the look-back period / look-back days
    estimated requirement = average daily use * planning period
    suggested quantity = max(0, estimated requirement - usable stock)
    """
    start = lookback_start(today, lookback_days)
    items = conn.execute(
        "SELECT * FROM items ORDER BY item_name COLLATE NOCASE"
    ).fetchall()
    plans = []
    for item in items:
        usable = usable_stock(conn, item["item_id"], today)
        used_rows = conn.execute(
            """
            SELECT quantity_used FROM consumption_records
            WHERE item_id = ? AND consumption_date >= ? AND consumption_date <= ?
            """,
            (item["item_id"], start.isoformat(), today.isoformat()),
        ).fetchall()
        has_estimate = len(used_rows) > 0
        if not has_estimate:
            plans.append(
                {
                    "item_id": item["item_id"],
                    "item_name": item["item_name"],
                    "unit": item["unit"],
                    "usable_stock": usable,
                    "total_consumed": D(0),
                    "lookback_days": lookback_days,
                    "planning_days": planning_days,
                    "avg_daily": D(0),
                    "estimated_requirement": D(0),
                    "suggested_quantity": D(0),
                    "has_estimate": False,
                    "needs_purchase": False,
                    "message": (
                        f"No estimate can be made because {item['item_name']} has no "
                        f"consumption in the last {lookback_days} days."
                    ),
                }
            )
            continue
        total = sum((D(row["quantity_used"]) for row in used_rows), D(0))
        avg_daily = D(total / D(lookback_days))
        required = D(avg_daily * D(planning_days))
        suggested = required - usable
        if suggested < 0:
            suggested = D(0)
        else:
            suggested = D(suggested)
        plans.append(
            {
                "item_id": item["item_id"],
                "item_name": item["item_name"],
                "unit": item["unit"],
                "usable_stock": usable,
                "total_consumed": total,
                "lookback_days": lookback_days,
                "planning_days": planning_days,
                "avg_daily": avg_daily,
                "estimated_requirement": required,
                "suggested_quantity": suggested,
                "has_estimate": True,
                "needs_purchase": suggested > 0,
                "message": "",
            }
        )
    plans.sort(
        key=lambda plan: (
            0 if plan["needs_purchase"] else 1 if plan["has_estimate"] else 2,
            -plan["suggested_quantity"],
            plan["item_name"].lower(),
        )
    )
    return plans


def save_plans(conn, plans: list[dict], today: date) -> None:
    conn.execute("DELETE FROM purchase_plans")
    for plan in plans:
        if not plan["has_estimate"]:
            continue
        conn.execute(
            """
            INSERT INTO purchase_plans (
                item_id, estimated_requirement, suggested_quantity, plan_date
            ) VALUES (?, ?, ?, ?)
            """,
            (
                plan["item_id"],
                float(plan["estimated_requirement"]),
                float(plan["suggested_quantity"]),
                today.isoformat(),
            ),
        )
    conn.commit()
