"""Module 5: consumption prediction."""
from datetime import datetime

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

import db
from ml.forecaster import forecast, load_info
from modules.billing import estimate_bill
from modules.common import login_required
from modules.readings import get_readings

bp = Blueprint("prediction", __name__, url_prefix="/prediction")
PERIODS = {7: "Next 7 days", 30: "Next 30 days"}


@bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    uid = g.user["user_id"]
    days = request.values.get("days", 30, type=int)
    if days not in PERIODS:
        days = 30
    readings = get_readings(uid)
    result = forecast([(r["reading_date"], r["units_kwh"]) for r in readings], days)
    total = cost = None
    chart = None
    if result:
        total = sum(v for _, v in result["points"])
        # bill slabs are monthly, so a shorter period is priced at the monthly average rate
        cost = estimate_bill(total) if days == 30 else \
            round(estimate_bill(total * 30 / days) * days / 30, 2)
        past = readings[-30:]
        gap = [None] * len(result["points"])
        chart = {"labels": [r["reading_date"] for r in past] +
                           [str(d) for d, _ in result["points"]],
                 "series": [
                     {"label": "Actual", "values": [r["units_kwh"] for r in past] + gap},
                     {"label": "Predicted", "values": [None] * len(past) +
                      [round(v, 2) for _, v in result["points"]]}]}
    if request.method == "POST" and result:
        period = f"{PERIODS[days]} from {result['points'][0][0]}"
        db.execute("INSERT INTO predictions (user_id, period, predicted_kwh, estimated_cost, "
                   "created_at) VALUES (?, ?, ?, ?, ?)",
                   (uid, period, round(total, 2), cost,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        flash("Prediction saved to history.", "success")
        return redirect(url_for("prediction.index", days=days))
    history = db.query("SELECT * FROM predictions WHERE user_id = ? "
                       "ORDER BY prediction_id DESC LIMIT 10", (uid,))
    return render_template("prediction.html", result=result, days=days, total=total, cost=cost,
                           chart=chart, history=history)


@bp.route("/model")
@login_required
def model():
    info = load_info()
    chart = None
    if info:
        c = info["chart"]
        chart = {"labels": c["labels"], "series": [
            {"label": "Actual", "values": c["actual"]},
            {"label": "Predicted", "values": c["predicted"]}]}
    return render_template("model.html", info=info, chart=chart)
