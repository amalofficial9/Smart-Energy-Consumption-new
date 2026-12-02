"""Module 4: dashboard and analysis."""
from collections import OrderedDict
from datetime import date, timedelta

from flask import Blueprint, g, redirect, render_template, url_for

import db
from modules.appliances import appliance_usage
from modules.billing import latest_month_summary
from modules.common import login_required
from modules.readings import get_readings

bp = Blueprint("dashboard", __name__)


def group_totals(readings, key, limit):
    totals = OrderedDict()
    for r in readings:
        label = key(date.fromisoformat(r["reading_date"]))
        totals[label] = totals.get(label, 0) + r["units_kwh"]
    labels = list(totals)[-limit:]
    return {"labels": labels, "values": [round(totals[k], 2) for k in labels]}


@bp.route("/")
def home():
    return redirect(url_for("dashboard.index" if g.user else "auth.login"))


@bp.route("/dashboard")
@login_required
def index():
    uid = g.user["user_id"]
    readings = get_readings(uid)
    summary = latest_month_summary(uid)
    budget = g.user["monthly_budget"]
    used = 100 * summary["cost"] / budget if summary and budget > 0 else None
    charts = {
        "daily": group_totals(readings, lambda d: d.strftime("%d %b %y"), 30),
        "weekly": group_totals(readings, lambda d: "Week of " +
                               (d - timedelta(days=d.weekday())).strftime("%d %b %y"), 12),
        "monthly": group_totals(readings, lambda d: d.strftime("%b %Y"), 12),
    }
    appliances = appliance_usage(uid)
    alerts = db.query("SELECT * FROM alerts WHERE user_id = ? AND is_read = 0 "
                      "ORDER BY alert_id DESC LIMIT 5", (uid,))
    return render_template("dashboard.html", summary=summary, used=used, charts=charts,
                           appliances=appliances[:5], alerts=alerts, has_data=bool(readings))
