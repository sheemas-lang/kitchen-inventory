"""Web pages for the five kitchen modules."""

from datetime import date

from flask import abort, flash, redirect, render_template, request, url_for

from kitchen.consumption import record_consumption
from kitchen.db import get_db, get_settings, update_settings
from kitchen.expiry import monitor_expiry
from kitchen.inventory import (
    add_batch,
    add_item,
    delete_batch,
    delete_item,
    get_batch,
    get_item,
    list_batches,
    list_inventory,
    recent_consumption,
    update_batch,
    update_item,
)
from kitchen.low_stock import identify_low_stock
from kitchen.planning import build_plan, save_plans
from kitchen.seed import clear_all, seed_demo
from kitchen.validate import InputError, fmt_qty, parse_whole_number


def register_routes(app):
    @app.errorhandler(404)
    def not_found(_error):
        return render_template("404.html"), 404

    @app.get("/")
    def dashboard():
        conn = get_db()
        today = date.today()
        settings = get_settings(conn)
        inventory = list_inventory(conn, today, settings["expiry_threshold_days"])
        expiry = monitor_expiry(conn, today, settings["expiry_threshold_days"])
        low = identify_low_stock(conn, today)
        plans = build_plan(conn, today, settings["lookback_days"], settings["planning_days"])
        to_buy = [plan for plan in plans if plan["needs_purchase"]]
        names = {item["item_name"] for item in inventory}
        show_sample = {"Rice", "Milk", "Tomatoes", "Onions"}.issubset(names)
        return render_template(
            "dashboard.html",
            today=today,
            settings=settings,
            inventory=inventory,
            expiry=expiry[:5],
            expiry_count=len(expiry),
            low=low[:5],
            low_count=len(low),
            to_buy=to_buy[:5],
            to_buy_count=len(to_buy),
            show_sample=show_sample,
        )

    @app.get("/inventory")
    def inventory():
        conn = get_db()
        today = date.today()
        settings = get_settings(conn)
        return render_template(
            "inventory.html",
            items=list_inventory(conn, today, settings["expiry_threshold_days"]),
            today=today,
        )

    @app.route("/items/new", methods=["GET", "POST"])
    def new_item():
        today = date.today()
        form = {
            "item_name": "",
            "unit": "kg",
            "reorder_level": "",
            "quantity": "",
            "purchase_date": today.isoformat(),
            "expiry_date": "",
        }
        if request.method == "POST":
            form = {key: request.form.get(key, "") for key in form}
            try:
                item_id = add_item(
                    get_db(),
                    form["item_name"],
                    form["unit"],
                    form["reorder_level"],
                    form["quantity"],
                    form["purchase_date"],
                    form["expiry_date"],
                )
            except InputError as exc:
                return render_template("item_form.html", form=form, error=str(exc)), 400
            flash("Ingredient added to the inventory.", "success")
            return redirect(url_for("item_detail", item_id=item_id))
        return render_template("item_form.html", form=form, error=None)

    @app.route("/items/<int:item_id>", methods=["GET"])
    def item_detail(item_id):
        return _render_item(item_id)

    @app.post("/items/<int:item_id>/update")
    def update_item_route(item_id):
        form = {
            "item_name": request.form.get("item_name", ""),
            "unit": request.form.get("unit", ""),
            "reorder_level": request.form.get("reorder_level", ""),
        }
        try:
            update_item(get_db(), item_id, form["item_name"], form["unit"], form["reorder_level"])
        except InputError as exc:
            return _render_item(item_id, item_error=str(exc), item_form=form), 400
        flash("Ingredient updated.", "success")
        return redirect(url_for("item_detail", item_id=item_id))

    @app.post("/items/<int:item_id>/delete")
    def delete_item_route(item_id):
        delete_item(get_db(), item_id)
        flash("Ingredient deleted.", "success")
        return redirect(url_for("inventory"))

    @app.post("/items/<int:item_id>/batches")
    def add_batch_route(item_id):
        form = {
            "quantity": request.form.get("quantity", ""),
            "purchase_date": request.form.get("purchase_date", ""),
            "expiry_date": request.form.get("expiry_date", ""),
        }
        try:
            add_batch(get_db(), item_id, form["quantity"], form["purchase_date"], form["expiry_date"])
        except InputError as exc:
            return _render_item(item_id, batch_error=str(exc), batch_form=form), 400
        flash("Stock batch added.", "success")
        return redirect(url_for("item_detail", item_id=item_id))

    @app.route("/batches/<int:batch_id>/edit", methods=["GET", "POST"])
    def batch_edit(batch_id):
        batch = get_batch(get_db(), batch_id)
        if batch is None:
            abort(404)
        form = {
            "quantity": request.form.get("quantity", fmt_qty(batch["quantity"])),
            "purchase_date": request.form.get("purchase_date", batch["purchase_date"]),
            "expiry_date": request.form.get("expiry_date", batch["expiry_date"]),
        }
        error = None
        if request.method == "POST":
            try:
                update_batch(
                    get_db(),
                    batch_id,
                    form["quantity"],
                    form["purchase_date"],
                    form["expiry_date"],
                )
            except InputError as exc:
                error = str(exc)
            else:
                flash("Stock batch updated.", "success")
                return redirect(url_for("item_detail", item_id=batch["item_id"]))
        return render_template("batch_form.html", batch=batch, form=form, error=error)

    @app.post("/batches/<int:batch_id>/delete")
    def delete_batch_route(batch_id):
        batch = get_batch(get_db(), batch_id)
        if batch is None:
            abort(404)
        delete_batch(get_db(), batch_id)
        flash("Stock batch deleted.", "success")
        return redirect(url_for("item_detail", item_id=batch["item_id"]))

    @app.route("/consume", methods=["GET", "POST"])
    def consume():
        conn = get_db()
        today = date.today()
        settings = get_settings(conn)
        items = list_inventory(conn, today, settings["expiry_threshold_days"])
        form = {
            "item_id": request.values.get("item_id") or request.args.get("item", ""),
            "quantity_used": request.form.get("quantity_used", ""),
            "consumption_date": request.values.get("consumption_date", today.isoformat()),
            "next": request.form.get("next", ""),
        }
        if request.method == "POST":
            try:
                item_id = int(form["item_id"])
            except (TypeError, ValueError):
                return (
                    render_template(
                        "consume.html",
                        items=items,
                        form=form,
                        error="Choose an ingredient.",
                        today=today,
                    ),
                    400,
                )
            try:
                record_consumption(
                    conn,
                    item_id,
                    form["quantity_used"],
                    form["consumption_date"],
                    today,
                )
            except InputError as exc:
                return (
                    render_template(
                        "consume.html",
                        items=items,
                        form=form,
                        error=str(exc),
                        today=today,
                    ),
                    400,
                )
            flash("Use recorded. Stock was taken from the batch that expires first.", "success")
            if form["next"] == "item":
                return redirect(url_for("item_detail", item_id=item_id))
            return redirect(url_for("consume"))
        return render_template("consume.html", items=items, form=form, error=None, today=today)

    @app.get("/expiry")
    def expiry():
        conn = get_db()
        today = date.today()
        settings = get_settings(conn)
        return render_template(
            "expiry.html",
            batches=monitor_expiry(conn, today, settings["expiry_threshold_days"]),
            settings=settings,
            today=today,
        )

    @app.get("/low-stock")
    def low_stock():
        conn = get_db()
        today = date.today()
        return render_template(
            "low_stock.html",
            items=identify_low_stock(conn, today),
            today=today,
        )

    @app.get("/plan")
    def plan():
        conn = get_db()
        today = date.today()
        settings = get_settings(conn)
        plans = build_plan(conn, today, settings["lookback_days"], settings["planning_days"])
        save_plans(conn, plans, today)
        return render_template("plan.html", plans=plans, settings=settings, today=today)

    @app.route("/settings", methods=["GET", "POST"])
    def settings():
        conn = get_db()
        current = get_settings(conn)
        error = None
        if request.method == "POST":
            try:
                threshold = parse_whole_number(
                    request.form.get("expiry_threshold_days"),
                    "Expiry alert threshold",
                    minimum=0,
                )
                lookback = parse_whole_number(
                    request.form.get("lookback_days"),
                    "Consumption look-back period",
                    minimum=1,
                )
                planning = parse_whole_number(
                    request.form.get("planning_days"),
                    "Planning period",
                    minimum=1,
                )
                update_settings(conn, threshold, lookback, planning)
            except InputError as exc:
                error = str(exc)
                current = {
                    "expiry_threshold_days": request.form.get("expiry_threshold_days", ""),
                    "lookback_days": request.form.get("lookback_days", ""),
                    "planning_days": request.form.get("planning_days", ""),
                }
            else:
                flash("Settings saved.", "success")
                return redirect(url_for("settings"))
        return render_template("settings.html", settings=current, error=error)

    @app.post("/settings/reload-sample")
    def reload_sample():
        conn = get_db()
        clear_all(conn)
        seed_demo(conn)
        flash("Sample kitchen loaded.", "success")
        return redirect(url_for("dashboard"))

    @app.post("/settings/clear")
    def clear_data():
        clear_all(get_db())
        flash("All kitchen records were cleared.", "success")
        return redirect(url_for("inventory"))

    def _render_item(item_id, item_error=None, batch_error=None, item_form=None, batch_form=None):
        conn = get_db()
        item = get_item(conn, item_id)
        if item is None:
            abort(404)
        today = date.today()
        settings = get_settings(conn)
        if item_form is None:
            item_form = {
                "item_name": item["item_name"],
                "unit": item["unit"],
                "reorder_level": fmt_qty(item["reorder_level"]),
            }
        if batch_form is None:
            batch_form = {
                "quantity": "",
                "purchase_date": today.isoformat(),
                "expiry_date": "",
            }
        status = 400 if item_error or batch_error else 200
        return (
            render_template(
                "item_detail.html",
                item=item,
                batches=list_batches(conn, item_id, today, settings["expiry_threshold_days"]),
                history=recent_consumption(conn, item_id),
                item_form=item_form,
                batch_form=batch_form,
                item_error=item_error,
                batch_error=batch_error,
                today=today,
            ),
            status,
        )
