"""Admin: manage user accounts and tariff slabs."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import db
from modules.common import admin_required, to_number

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/users")
@admin_required
def users():
    rows = db.query("SELECT user_id, name, email, role FROM users ORDER BY user_id")
    return render_template("admin_users.html", users=rows)


def _other_user(user_id):
    if user_id == g.user["user_id"]:
        abort(400, "You cannot change your own account here.")
    if not db.query_one("SELECT user_id FROM users WHERE user_id = ?", (user_id,)):
        abort(404)


@bp.route("/users/<int:user_id>/role", methods=["POST"])
@admin_required
def change_role(user_id):
    _other_user(user_id)
    role = request.form.get("role")
    if role not in ("user", "admin"):
        abort(400)
    db.execute("UPDATE users SET role = ? WHERE user_id = ?", (role, user_id))
    flash("Role updated.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    _other_user(user_id)
    for table in ("appliances", "readings", "predictions", "alerts", "users"):
        db.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,), commit=False)
    db.commit()
    flash("User and their data deleted.", "info")
    return redirect(url_for("admin.users"))


def parse_slabs(limits, rates):
    """Build continuous slabs from upper limits and rates; the last limit is blank."""
    pairs = [(l.strip(), r.strip()) for l, r in zip(limits, rates) if l.strip() or r.strip()]
    if not pairs:
        raise ValueError("Enter at least one slab.")
    slabs, low = [], 0.0
    for index, (limit, rate) in enumerate(pairs):
        price = to_number(rate, "Rate", 0, 1000)
        if index == len(pairs) - 1:
            if limit:
                raise ValueError("Leave the upper limit of the last slab blank.")
            slabs.append((low, None, price))
        else:
            high = to_number(limit, "Upper limit", 0, 1e6)
            if high <= low:
                raise ValueError("Upper limits must increase from one slab to the next.")
            slabs.append((low, high, price))
            low = high
    return slabs


@bp.route("/tariffs", methods=["GET", "POST"])
@admin_required
def tariffs():
    if request.method == "POST":
        try:
            slabs = parse_slabs(request.form.getlist("max_units"), request.form.getlist("rate"))
        except ValueError as error:
            flash(str(error), "danger")
        else:
            db.execute("DELETE FROM tariffs", commit=False)
            for slab in slabs:
                db.execute("INSERT INTO tariffs (min_units, max_units, rate_per_unit) "
                           "VALUES (?, ?, ?)", slab, commit=False)
            db.commit()
            flash("Tariff slabs saved.", "success")
        return redirect(url_for("admin.tariffs"))
    rows = db.query("SELECT * FROM tariffs ORDER BY min_units")
    return render_template("admin_tariffs.html", rows=rows, blanks=max(2, 6 - len(rows)))
