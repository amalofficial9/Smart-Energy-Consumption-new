"""Helpers shared by the modules."""
import math
from datetime import date, datetime
from functools import wraps

from flask import abort, flash, g, redirect, url_for


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in first.", "warning")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def to_number(text, label, minimum=0.0, maximum=1e9):
    """Convert form text to a number inside the allowed range."""
    try:
        value = float(str(text).strip())
    except ValueError:
        raise ValueError(f"{label} must be a number.")
    if not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"{label} must be between {minimum:g} and {maximum:g}.")
    return value


def to_date(text):
    """Accept YYYY-MM-DD or DD/MM/YYYY or DD-MM-YYYY. Future dates are rejected."""
    text = str(text).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            value = datetime.strptime(text, fmt).date()
        except ValueError:
            continue
        if value > date.today():
            raise ValueError("Date cannot be in the future.")
        if value.year < 2000:
            raise ValueError("Date must be in the year 2000 or later.")
        return value
    raise ValueError(f"Invalid date '{text}'. Use YYYY-MM-DD or DD/MM/YYYY.")
