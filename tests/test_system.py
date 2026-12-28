"""Checks mapped to the test cases in the project report."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from kitchen.consumption import record_consumption
from kitchen.db import connect, init_db
from kitchen.expiry import monitor_expiry
from kitchen.inventory import add_batch, add_item, get_batch, list_batches, list_inventory, usable_stock
from kitchen.low_stock import identify_low_stock
from kitchen.planning import build_plan
from kitchen.seed import seed_demo
from kitchen.validate import D, InputError


@pytest.fixture()
def conn(tmp_path):
    path = tmp_path / "kitchen.db"
    connection = connect(path)
    init_db(connection)
    yield connection
    connection.close()


def add(conn, name, qty, purchase, expiry, reorder="5", unit="kg"):
    return add_item(conn, name, unit, reorder, qty, purchase, expiry)


def test_tc01_add_record(conn):
    today = date(2026, 12, 3)
    add(conn, "Rice", "20", today, today + timedelta(days=30))
    items = list_inventory(conn, today, 3)
    assert len(items) == 1
    assert items[0]["item_name"] == "Rice"
    assert items[0]["usable"] == D(20)
    assert items[0]["nearest_expiry"] == "2027-01-02"


def test_tc02_empty_quantity_is_rejected(conn):
    today = date(2026, 12, 3)
    with pytest.raises(InputError, match="Quantity is required"):
        add(conn, "Rice", "", today, today + timedelta(days=10))
    assert list_inventory(conn, today, 3) == []


def test_tc03_expiry_before_purchase_is_rejected(conn):
    today = date(2026, 12, 3)
    with pytest.raises(InputError, match="earlier than the purchase date"):
        add(conn, "Rice", "5", today, today - timedelta(days=1))
    assert list_inventory(conn, today, 3) == []


def test_tc04_consumption_reduces_stock_and_stores_record(conn):
    today = date(2026, 12, 3)
    item = add(conn, "Rice", "20", today, today + timedelta(days=30))
    record_consumption(conn, item, "5", today, today)
    assert usable_stock(conn, item, today) == D(15)
    stored = conn.execute("SELECT quantity_used FROM consumption_records").fetchone()
    assert D(stored["quantity_used"]) == D(5)


def test_tc05_consumption_above_stock_is_rejected(conn):
    today = date(2026, 12, 3)
    item = add(conn, "Rice", "5", today, today + timedelta(days=30))
    with pytest.raises(InputError, match="rejected"):
        record_consumption(conn, item, "8", today, today)
    assert usable_stock(conn, item, today) == D(5)
    assert conn.execute("SELECT COUNT(*) AS n FROM consumption_records").fetchone()["n"] == 0


def test_tc06_inventory_lists_quantities_and_dates(conn):
    today = date(2026, 12, 3)
    add(conn, "Rice", "10", today, today + timedelta(days=30))
    add(conn, "Milk", "4", today, today + timedelta(days=2), unit="L")
    add(conn, "Salt", "2", today, today + timedelta(days=100))
    items = list_inventory(conn, today, 3)
    assert [item["item_name"] for item in items] == ["Milk", "Rice", "Salt"]
    assert all(item["usable"] > 0 and item["nearest_expiry"] for item in items)


def test_tc07_near_expiry_within_threshold(conn):
    today = date(2026, 12, 3)
    add(conn, "Milk", "4", today, today + timedelta(days=2), unit="L")
    marked = monitor_expiry(conn, today, 3)
    assert len(marked) == 1
    assert marked[0]["status"] == "near_expiry"
    assert marked[0]["days_left"] == 2


def test_tc08_expired_yesterday(conn):
    today = date(2026, 12, 3)
    add(conn, "Milk", "4", today - timedelta(days=5), today - timedelta(days=1), unit="L")
    marked = monitor_expiry(conn, today, 3)
    assert marked[0]["status"] == "expired"
    assert marked[0]["days_left"] == -1


def test_tc09_in_date_batch_is_not_listed(conn):
    today = date(2026, 12, 3)
    add(conn, "Rice", "4", today, today + timedelta(days=10))
    assert monitor_expiry(conn, today, 3) == []


def test_tc10_low_stock_when_usable_is_below_reorder(conn):
    today = date(2026, 12, 3)
    add(conn, "Rice", "4", today, today + timedelta(days=10), reorder="5")
    flagged = identify_low_stock(conn, today)
    assert [item["item_name"] for item in flagged] == ["Rice"]


def test_tc11_not_flagged_when_usable_is_above_reorder(conn):
    today = date(2026, 12, 3)
    add(conn, "Rice", "8", today, today + timedelta(days=10), reorder="5")
    assert identify_low_stock(conn, today) == []


def test_tc12_purchase_suggestion_matches_report_example(conn):
    today = date(2026, 12, 3)
    item = add(conn, "Rice", "40", today, today + timedelta(days=30))
    record_consumption(conn, item, "30", today, today)
    plan = build_plan(conn, today, 10, 7)[0]
    assert plan["usable_stock"] == D(10)
    assert plan["estimated_requirement"] == D(21)
    assert plan["suggested_quantity"] == D(11)


def test_tc13_suggestion_is_zero_when_stock_covers_requirement(conn):
    today = date(2026, 12, 3)
    item = add(conn, "Rice", "55", today, today + timedelta(days=30))
    record_consumption(conn, item, "30", today, today)
    plan = build_plan(conn, today, 10, 7)[0]
    assert plan["usable_stock"] == D(25)
    assert plan["estimated_requirement"] == D(21)
    assert plan["suggested_quantity"] == D(0)


def test_tc14_no_consumption_means_no_estimate(conn):
    today = date(2026, 12, 3)
    add(conn, "Salt", "4", today, today + timedelta(days=100))
    plan = build_plan(conn, today, 10, 7)[0]
    assert plan["has_estimate"] is False
    assert "No estimate can be made" in plan["message"]


def test_tc15_record_persists_after_reopen(tmp_path):
    path = tmp_path / "persist.db"
    today = date(2026, 12, 3)
    first = connect(path)
    init_db(first)
    add(first, "Rice", "10", today, today + timedelta(days=30))
    first.close()
    second = connect(path)
    items = list_inventory(second, today, 3)
    second.close()
    assert len(items) == 1
    assert items[0]["item_name"] == "Rice"


def test_tc16_consumption_takes_earliest_expiry_first(conn):
    today = date(2026, 12, 3)
    item = add(conn, "Oil", "4", today, today + timedelta(days=5), unit="L", reorder="1")
    later = add_batch(conn, item, "10", today, today + timedelta(days=20))
    record_consumption(conn, item, "6", today, today)
    batches = list_batches(conn, item, today, 3)
    early = next(batch for batch in batches if batch["days_left"] == 5)
    late = next(batch for batch in batches if batch["batch_id"] == later)
    assert early["quantity"] == D(0)
    assert late["quantity"] == D(8)


def test_expired_stock_is_not_usable_or_consumed(conn):
    today = date(2026, 12, 3)
    item = add(conn, "Milk", "10", today - timedelta(days=8), today - timedelta(days=1), unit="L")
    add_batch(conn, item, "5", today, today + timedelta(days=4))
    assert usable_stock(conn, item, today) == D(5)
    record_consumption(conn, item, "4", today, today)
    batches = {batch["days_left"]: batch["quantity"] for batch in list_batches(conn, item, today, 3)}
    assert batches[-1] == D(10)
    assert batches[4] == D(1)


def test_boundary_threshold_and_reorder_level(conn):
    today = date(2026, 12, 3)
    add(conn, "Milk", "5", today, today + timedelta(days=3), unit="L", reorder="5")
    add(conn, "Rice", "5", today, today + timedelta(days=4), reorder="4")
    marked = monitor_expiry(conn, today, 3)
    assert [batch["item_name"] for batch in marked] == ["Milk"]
    flagged = [item["item_name"] for item in identify_low_stock(conn, today)]
    assert flagged == ["Milk"]


def test_schema_matches_the_report(conn):
    def columns(table):
        return [row["name"] for row in conn.execute(f"PRAGMA table_info({table})")]

    assert columns("items") == ["item_id", "item_name", "unit", "reorder_level"]
    assert columns("stock_batches") == [
        "batch_id", "item_id", "quantity", "purchase_date", "expiry_date"
    ]
    assert columns("consumption_records") == [
        "record_id", "item_id", "quantity_used", "consumption_date"
    ]
    assert columns("purchase_plans") == [
        "plan_id", "item_id", "estimated_requirement", "suggested_quantity", "plan_date"
    ]


def test_sample_kitchen_matches_report_example(conn):
    today = date(2026, 12, 3)
    seed_demo(conn, today)
    plans = {plan["item_name"]: plan for plan in build_plan(conn, today, 10, 7)}
    assert plans["Rice"]["estimated_requirement"] == D(21)
    assert plans["Rice"]["suggested_quantity"] == D(11)
    assert plans["Onions"]["suggested_quantity"] == D(0)
    assert plans["Salt"]["has_estimate"] is False
    expiry = monitor_expiry(conn, today, 3)
    assert [batch["item_name"] for batch in expiry] == ["Tomatoes", "Cooking oil", "Milk"]
    assert "Sugar" not in {batch["item_name"] for batch in expiry}
    low = {item["item_name"] for item in identify_low_stock(conn, today)}
    assert low == {"Milk", "Tomatoes"}


def test_web_validation_and_pages(tmp_path):
    from app import create_app

    application = create_app(tmp_path / "web.db", seed=False)
    client = application.test_client()
    today = date.today()
    rejected = client.post(
        "/items/new",
        data={
            "item_name": "Rice",
            "unit": "kg",
            "reorder_level": "5",
            "quantity": "",
            "purchase_date": today.isoformat(),
            "expiry_date": (today + timedelta(days=10)).isoformat(),
        },
    )
    assert rejected.status_code == 400
    assert b"Quantity is required" in rejected.data

    bad_dates = client.post(
        "/items/new",
        data={
            "item_name": "Rice",
            "unit": "kg",
            "reorder_level": "5",
            "quantity": "5",
            "purchase_date": today.isoformat(),
            "expiry_date": (today - timedelta(days=1)).isoformat(),
        },
    )
    assert bad_dates.status_code == 400
    assert b"earlier than the purchase date" in bad_dates.data

    for path in ("/", "/inventory", "/items/new", "/consume", "/expiry", "/low-stock", "/plan", "/settings"):
        assert client.get(path).status_code == 200
