"""Smart Energy Consumption - main application.

Run with:  python app.py   then open http://127.0.0.1:5000
"""
import hmac
import secrets

from flask import Flask, abort, g, render_template, request, session

import db
from config import load_config
from ml.forecaster import load_info
from modules import admin, appliances, auth, billing, dashboard, prediction, readings, reports


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.update(load_config())
    app.config.update(overrides or {})
    app.teardown_appcontext(db.close_db)

    for module in (auth, dashboard, appliances, readings, prediction, billing, reports, admin):
        app.register_blueprint(module.bp)

    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return session["csrf"]

    @app.before_request
    def load_user_and_check_csrf():
        g.user = None
        if request.endpoint == "static":
            return
        if request.method == "POST":
            sent = request.form.get("csrf_token", "")
            if not hmac.compare_digest(sent.encode(), session.get("csrf", "").encode()) or not sent:
                abort(400, "The form expired. Go back, refresh the page and try again.")
        if "user_id" in session:
            g.user = db.query_one("SELECT * FROM users WHERE user_id = ?", (session["user_id"],))

    @app.context_processor
    def shared_values():
        unread = 0
        if g.get("user"):
            unread = db.query_one("SELECT COUNT(*) AS n FROM alerts WHERE user_id = ? "
                                  "AND is_read = 0", (g.user["user_id"],))["n"]
        info = load_info()
        return {"csrf_token": csrf_token, "unread": unread,
                "demo_model": bool(info and info.get("source") == "demo")}

    def error_page(error):
        return render_template("error.html", error=error), error.code

    for code in (400, 403, 404, 413):
        app.register_error_handler(code, error_page)

    with app.app_context():
        db.init_db()
    return app


if __name__ == "__main__":
    create_app().run(debug=False, port=5000)
