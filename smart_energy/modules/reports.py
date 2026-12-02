"""Module 7: energy-saving tips and report download."""
import csv
import io
from datetime import date, timedelta

from flask import Blueprint, Response, flash, g, redirect, render_template, request, url_for

from modules.appliances import appliance_usage
from modules.billing import estimate_bill, latest_month_summary
from modules.common import login_required, to_date
from modules.readings import get_readings

bp = Blueprint("reports", __name__)

APPLIANCE_ADVICE = [
    (("ac", "air condition"), "Set the air conditioner to 24-26 °C and clean its filter regularly."),
    (("geyser", "heater"), "Switch the water heater on only when needed and lower its thermostat."),
    (("fridge", "refrigerator"), "Keep the refrigerator away from heat and check the door seal."),
    (("fan",), "A BLDC fan uses noticeably less power than a conventional ceiling fan."),
    (("bulb", "light", "lamp", "tube"), "Use LED lamps and switch off lights in empty rooms."),
    (("tv", "television", "computer", "laptop"), "Switch off at the plug instead of standby."),
    (("pump", "motor"), "Fix leaks and fit a float switch so the pump does not overrun."),
    (("iron", "washing", "washer"), "Iron and wash in full batches instead of several small ones."),
]


def matches(name, words):
    """Whole-word match for short words, so 'ac' does not match 'machine'."""
    lowered = name.lower()
    tokens = lowered.replace("-", " ").split()
    return any(w in tokens or w + "s" in tokens if len(w) <= 3 else w in lowered for w in words)


def build_tips(readings, appliances, budget, summary):
    tips = []
    for item in appliances[:3]:
        cut = min(1, item["hours_per_day"])
        saving = item["power_watts"] * cut * 30 / 1000
        advice = next((text for words, text in APPLIANCE_ADVICE if matches(item["name"], words)),
                      "Check whether it needs to run this long.")
        # always-on appliances (such as a fridge) cannot simply be run for less time
        if 0 < cut and item["hours_per_day"] < 24:
            advice += (f" Cutting its use by {cut:g} hour(s) a day saves about "
                       f"{saving:.1f} kWh a month.")
        tips.append((f"{item['name']}: {item['share']:.0f}% of appliance use", advice))
    if len(readings) >= 14:
        last = [r["units_kwh"] for r in readings[-7:]]
        previous = [r["units_kwh"] for r in readings[-14:-7]]
        now, before = sum(last) / 7, sum(previous) / 7
        if before > 0 and now > before * 1.1:
            tips.append(("Usage is rising", f"Your last 7 readings average {100 * (now / before - 1):.0f}% "
                         "more than the 7 before. Check for appliances left on."))
        elif before > 0 and now < before * 0.9:
            tips.append(("Good progress", f"Your last 7 readings average {100 * (1 - now / before):.0f}% "
                         "less than the 7 before. Keep it up."))
        recent = readings[-28:]
        weekend = [r["units_kwh"] for r in recent
                   if date.fromisoformat(r["reading_date"]).weekday() >= 5]
        weekday = [r["units_kwh"] for r in recent
                   if date.fromisoformat(r["reading_date"]).weekday() < 5]
        if weekend and weekday and sum(weekday) > 0:
            ratio = (sum(weekend) / len(weekend)) / (sum(weekday) / len(weekday))
            if ratio > 1.15:
                tips.append(("High weekend use", f"Weekends use {100 * (ratio - 1):.0f}% more than "
                             "weekdays. Plan heavy appliance use carefully."))
    if budget > 0 and summary and summary["cost"] >= 0.8 * budget:
        tips.append(("Budget pressure", "Your estimated bill is close to or above your budget. "
                     "Start with the highest consuming appliance."))
    if not tips:
        tips.append(("Add more data", "Add appliances and at least 14 daily readings to get "
                     "suggestions based on your usage."))
    return tips


@bp.route("/tips")
@login_required
def tips():
    uid = g.user["user_id"]
    return render_template("tips.html", tips=build_tips(
        get_readings(uid), appliance_usage(uid), g.user["monthly_budget"],
        latest_month_summary(uid)))


@bp.route("/report")
@login_required
def report():
    try:
        end = to_date(request.args["end"]) if request.args.get("end") else date.today()
        start = to_date(request.args["start"]) if request.args.get("start") \
            else end - timedelta(days=29)
        if start > end:
            raise ValueError("Start date must be before end date.")
    except ValueError as error:
        flash(str(error), "danger")
        return redirect(url_for("reports.report"))
    rows = [r for r in get_readings(g.user["user_id"])
            if start.isoformat() <= r["reading_date"] <= end.isoformat()]
    total = sum(r["units_kwh"] for r in rows)
    if request.args.get("format") == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["date", "units_kwh", "source"])
        writer.writerows([r["reading_date"], r["units_kwh"], r["source"]] for r in rows)
        return Response(out.getvalue(), mimetype="text/csv", headers={
            "Content-Disposition": f"attachment; filename=energy_report_{start}_{end}.csv"})
    stats = None
    if rows:
        stats = {"average": total / len(rows),
                 "highest": max(rows, key=lambda r: r["units_kwh"]),
                 "lowest": min(rows, key=lambda r: r["units_kwh"])}
    # slab cost is exact only for one month of use; longer ranges are priced per month
    months = {}
    for r in rows:
        months[r["reading_date"][:7]] = months.get(r["reading_date"][:7], 0) + r["units_kwh"]
    cost = sum(estimate_bill(units) for units in months.values())
    return render_template("report.html", rows=rows, total=total, cost=cost, stats=stats,
                           start=start.isoformat(), end=end.isoformat(),
                           appliances=appliance_usage(g.user["user_id"]))
