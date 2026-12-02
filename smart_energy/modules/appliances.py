"""Module 2: appliance management."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import db
from modules.common import login_required, to_number

bp = Blueprint("appliances", __name__, url_prefix="/appliances")


def appliance_usage(user_id):
    """Estimated monthly (30 day) energy of each appliance, highest first."""
    items = db.query("SELECT * FROM appliances WHERE user_id = ?", (user_id,))
    for item in items:
        item["monthly_kwh"] = item["power_watts"] * item["hours_per_day"] * 30 / 1000
    total = sum(i["monthly_kwh"] for i in items)
    for item in items:
        item["share"] = 100 * item["monthly_kwh"] / total if total else 0
    return sorted(items, key=lambda i: i["monthly_kwh"], reverse=True)


def _read_form():
    name = request.form.get("name", "").strip()
    if not 1 <= len(name) <= 100:
        raise ValueError("Appliance name must be 1 to 100 characters.")
    watts = to_number(request.form.get("power_watts", ""), "Power (watts)", 1, 20000)
    hours = to_number(request.form.get("hours_per_day", ""), "Hours per day", 0, 24)
    return name, watts, hours


def _own(appliance_id):
    item = db.query_one("SELECT * FROM appliances WHERE appliance_id = ? AND user_id = ?",
                        (appliance_id, g.user["user_id"]))
    if item is None:
        abort(404)
    return item


@bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    if request.method == "POST":
        try:
            name, watts, hours = _read_form()
        except ValueError as error:
            flash(str(error), "danger")
        else:
            db.execute("INSERT INTO appliances (user_id, name, power_watts, hours_per_day) "
                       "VALUES (?, ?, ?, ?)", (g.user["user_id"], name, watts, hours))
            flash("Appliance added.", "success")
        return redirect(url_for("appliances.index"))
    items = appliance_usage(g.user["user_id"])
    return render_template("appliances.html", items=items,
                           total=sum(i["monthly_kwh"] for i in items))


@bp.route("/<int:appliance_id>/edit", methods=["GET", "POST"])
@login_required
def edit(appliance_id):
    item = _own(appliance_id)
    if request.method == "POST":
        try:
            name, watts, hours = _read_form()
        except ValueError as error:
            flash(str(error), "danger")
        else:
            db.execute("UPDATE appliances SET name = ?, power_watts = ?, hours_per_day = ? "
                       "WHERE appliance_id = ?", (name, watts, hours, appliance_id))
            flash("Appliance updated.", "success")
            return redirect(url_for("appliances.index"))
    return render_template("appliance_edit.html", item=item)


@bp.route("/<int:appliance_id>/delete", methods=["POST"])
@login_required
def delete(appliance_id):
    _own(appliance_id)
    db.execute("DELETE FROM appliances WHERE appliance_id = ?", (appliance_id,))
    flash("Appliance deleted.", "info")
    return redirect(url_for("appliances.index"))
