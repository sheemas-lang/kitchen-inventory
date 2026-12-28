"""Smart inventory web app for an institutional kitchen.

Run from this folder:
    python app.py
Then open http://127.0.0.1:5000
"""

from pathlib import Path

from flask import Flask, redirect, request, session, url_for
from flask_babel import Babel, get_locale

from kitchen.db import close_db, get_db, init_db
from kitchen.inventory import count_items
from kitchen.routes import register_routes
from kitchen.seed import seed_demo
from kitchen.validate import fmt_qty, format_date


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB = BASE_DIR / "instance" / "kitchen.db"


def create_app(db_path=None, seed: bool = True) -> Flask:
    app = Flask(__name__)
    app.config["DATABASE"] = str(db_path or DEFAULT_DB)
    app.config["SECRET_KEY"] = "dev-kitchen-inventory"
    app.config["BABEL_DEFAULT_LOCALE"] = "en"
    app.config["BABEL_SUPPORTED_LOCALES"] = ["en", "kn", "hi", "te"]

    def select_locale():
        saved_language = session.get("language")
        if saved_language in app.config["BABEL_SUPPORTED_LOCALES"]:
            return saved_language
        return "en"

    babel = Babel()
    babel.init_app(app, locale_selector=select_locale)

    @app.context_processor
    def inject_locale():
        return {"get_locale": get_locale}

    @app.post("/language/<language>")
    def set_language(language):
        if language not in app.config["BABEL_SUPPORTED_LOCALES"]:
            return redirect(request.referrer or url_for("dashboard"))

        session["language"] = language
        return redirect(request.referrer or url_for("dashboard"))

    app.teardown_appcontext(close_db)

    @app.template_filter("qty")
    def qty_filter(value):
        return fmt_qty(value)

    @app.template_filter("dmy")
    def dmy_filter(value):
        if not value:
            return "-"
        return format_date(value)

    register_routes(app)

    with app.app_context():
        conn = get_db()
        init_db(conn)
        if seed and count_items(conn) == 0:
            seed_demo(conn)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)