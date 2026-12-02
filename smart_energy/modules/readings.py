"""Module 3: energy data input (manual readings and CSV upload)."""
import csv
import io
from datetime import date

from flask import (Blueprint, Response, abort, flash, g, redirect, render_template,
                   request, url_for)

import db
from modules.billing import check_budget
from modules.common import login_required, to_date, to_number

bp = Blueprint("readings", __name__, url_prefix="/readings")
MAX_ROWS = 5000
PAGE_SIZE = 30


def get_readings(user_id):
    """All readings of a user, oldest first."""
    return db.query("SELECT * FROM readings WHERE user_id = ? ORDER BY reading_date", (user_id,))


def save_reading(user_id, day, units, source, commit=True):
    """One reading per date: an existing date is updated. Returns True if updated."""
    old = db.query_one("SELECT reading_id FROM readings WHERE user_id = ? AND reading_date = ?",
                       (user_id, day.isoformat()))
    if old:
        db.execute("UPDATE readings SET units_kwh = ?, source = ? WHERE reading_id = ?",
                   (units, source, old["reading_id"]), commit=commit)
        return True
    db.execute("INSERT INTO readings (user_id, reading_date, units_kwh, source) "
               "VALUES (?, ?, ?, ?)", (user_id, day.isoformat(), units, source), commit=commit)
    return False


def parse_csv(text):
    """Validate the whole file. Returns (rows, errors)."""
    reader = csv.reader(io.StringIO(text))
    header = [h.strip().lower() for h in next(reader, [])]
    if "date" not in header or "units_kwh" not in header:
        return [], ["The first line must contain the columns: date,units_kwh"]
    d_col, u_col = header.index("date"), header.index("units_kwh")
    rows, errors, seen = [], [], set()
    for line, row in enumerate(reader, start=2):
        if not any(cell.strip() for cell in row):
            continue
        if len(rows) + len(errors) >= MAX_ROWS:
            errors.append(f"The file has more than {MAX_ROWS} rows.")
            break
        try:
            if len(row) <= max(d_col, u_col):
                raise ValueError("A value is missing.")
            day = to_date(row[d_col])
            units = to_number(row[u_col], "units_kwh", 0, 1000)
            if day in seen:
                raise ValueError(f"Date {day} appears more than once.")
            seen.add(day)
            rows.append((day, units))
        except ValueError as error:
            errors.append(f"Line {line}: {error}")
    if not rows and not errors:
        errors.append("The file has no data rows.")
    return rows, errors


@bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    uid = g.user["user_id"]
    if request.method == "POST":
        try:
            day = to_date(request.form.get("reading_date", ""))
            units = to_number(request.form.get("units_kwh", ""), "Units (kWh)", 0, 1000)
        except ValueError as error:
            flash(str(error), "danger")
        else:
            updated = save_reading(uid, day, units, "manual")
            check_budget(uid)
            flash("Reading updated." if updated else "Reading saved.", "success")
        return redirect(url_for("readings.index"))
    rows = list(reversed(get_readings(uid)))
    pages = max(1, -(-len(rows) // PAGE_SIZE))
    page = min(max(request.args.get("page", 1, type=int), 1), pages)
    return render_template("readings.html", rows=rows[(page - 1) * PAGE_SIZE:page * PAGE_SIZE],
                           page=page, pages=pages, total=len(rows),
                           today=date.today().isoformat())


@bp.route("/upload", methods=["POST"])
@login_required
def upload():
    uid = g.user["user_id"]
    file = request.files.get("file")
    if not file or not file.filename.lower().endswith(".csv"):
        flash("Choose a .csv file.", "danger")
        return redirect(url_for("readings.index"))
    try:
        text = file.read().decode("utf-8-sig")
        rows, errors = parse_csv(text)
    except (UnicodeDecodeError, csv.Error):
        rows, errors = [], ["The file is not a readable CSV text file."]
    if errors:
        # all or nothing, so a half imported file never happens
        flash("Nothing was imported. Please fix these problems:", "danger")
        for message in errors[:8]:
            flash(message, "warning")
        if len(errors) > 8:
            flash(f"...and {len(errors) - 8} more.", "warning")
    else:
        updated = sum(save_reading(uid, d, u, "csv", commit=False) for d, u in rows)
        db.commit()
        check_budget(uid)
        flash(f"Imported {len(rows)} readings ({updated} existing dates updated).", "success")
    return redirect(url_for("readings.index"))


@bp.route("/sample.csv")
@login_required
def sample():
    from datetime import timedelta
    lines = ["date,units_kwh"]
    for i in range(7, 0, -1):
        lines.append(f"{date.today() - timedelta(days=i)},{8 + (i % 3) * 1.2:.1f}")
    return Response("\n".join(lines) + "\n", mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=sample_readings.csv"})


@bp.route("/<int:reading_id>/delete", methods=["POST"])
@login_required
def delete(reading_id):
    uid = g.user["user_id"]
    if not db.query_one("SELECT reading_id FROM readings WHERE reading_id = ? AND user_id = ?",
                        (reading_id, uid)):
        abort(404)
    db.execute("DELETE FROM readings WHERE reading_id = ?", (reading_id,))
    flash("Reading deleted.", "info")
    return redirect(url_for("readings.index"))
