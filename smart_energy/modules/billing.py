"""Module 6: bill estimation and budget alerts."""
from datetime import datetime

from flask import Blueprint, flash, g, redirect, render_template, url_for

import db
from modules.common import login_required

bp = Blueprint("billing", __name__)
WARN_AT = 0.8


def get_tariffs():
    return db.query("SELECT * FROM tariffs ORDER BY min_units")


def bill_breakdown(units, tariffs=None):
    """Slab-wise (telescopic) bill: each rate applies only to units inside its slab."""
    rows = []
    for slab in tariffs if tariffs is not None else get_tariffs():
        high = slab["max_units"]
        top = units if high is None else min(units, high)
        used = max(0.0, top - slab["min_units"])
        rows.append({**slab, "used": used, "amount": used * slab["rate_per_unit"]})
    return rows


def estimate_bill(units, tariffs=None):
    return round(sum(r["amount"] for r in bill_breakdown(units, tariffs)), 2)


def latest_month_summary(user_id):
    """Units and estimated cost for the month of the newest reading."""
    last = db.query_one("SELECT reading_date FROM readings WHERE user_id = ? "
                        "ORDER BY reading_date DESC LIMIT 1", (user_id,))
    if not last:
        return None
    month = last["reading_date"][:7]
    year, number = int(month[:4]), int(month[5:])
    start = f"{month}-01"
    end = f"{year + number // 12}-{number % 12 + 1:02d}-01"
    row = db.query_one("SELECT SUM(units_kwh) AS units, COUNT(*) AS days FROM readings "
                       "WHERE user_id = ? AND reading_date >= ? AND reading_date < ?",
                       (user_id, start, end))
    units = float(row["units"] or 0)
    return {"month": month, "label": datetime(year, number, 1).strftime("%B %Y"),
            "units": units, "days": row["days"], "cost": estimate_bill(units)}


def check_budget(user_id):
    """Create an alert when the latest month reaches 80% or 100% of the budget."""
    user = db.query_one("SELECT monthly_budget FROM users WHERE user_id = ?", (user_id,))
    summary = latest_month_summary(user_id)
    if not user or not summary or user["monthly_budget"] <= 0:
        return
    budget, cost = user["monthly_budget"], summary["cost"]
    if cost >= budget:
        title = f"Budget exceeded for {summary['label']}"
    elif cost >= WARN_AT * budget:
        title = f"Nearing budget for {summary['label']}"
    else:
        return
    message = f"{title}: estimated bill Rs. {cost:.2f} against a budget of Rs. {budget:.2f}."
    # one alert per level and month; keep its figures up to date
    old = db.query_one("SELECT alert_id FROM alerts WHERE user_id = ? AND message LIKE ?",
                       (user_id, title + "%"))
    if old:
        db.execute("UPDATE alerts SET message = ? WHERE alert_id = ?", (message, old["alert_id"]))
        return
    db.execute("INSERT INTO alerts (user_id, message, created_at) VALUES (?, ?, ?)",
               (user_id, message, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))


@bp.route("/bill")
@login_required
def bill():
    summary = latest_month_summary(g.user["user_id"])
    rows = bill_breakdown(summary["units"] if summary else 0)
    return render_template("bill.html", summary=summary, rows=rows)


@bp.route("/alerts")
@login_required
def alerts():
    rows = db.query("SELECT * FROM alerts WHERE user_id = ? ORDER BY alert_id DESC",
                    (g.user["user_id"],))
    return render_template("alerts.html", rows=rows)


@bp.route("/alerts/read", methods=["POST"])
@login_required
def mark_read():
    db.execute("UPDATE alerts SET is_read = 1 WHERE user_id = ?", (g.user["user_id"],))
    flash("All alerts marked as read.", "success")
    return redirect(url_for("billing.alerts"))
