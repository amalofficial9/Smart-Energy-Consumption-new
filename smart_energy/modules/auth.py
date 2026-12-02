"""Module 1: user management (register, login, logout, profile)."""
import re

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import db
from modules.billing import check_budget
from modules.common import login_required, to_number

bp = Blueprint("auth", __name__)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def create_user(name, email, password, role="user"):
    """Validate and insert a user. Raises ValueError with a readable message."""
    name, email = name.strip(), email.strip().lower()
    if not 2 <= len(name) <= 100:
        raise ValueError("Name must be 2 to 100 characters.")
    if len(email) > 150 or not EMAIL_RE.match(email):
        raise ValueError("Enter a valid email address.")
    check_password_rules(password)
    if db.query_one("SELECT user_id FROM users WHERE email = ?", (email,)):
        raise ValueError("This email is already registered.")
    return db.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        (name, email, generate_password_hash(password), role))


def check_password_rules(password):
    if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Password needs at least 8 characters with a letter and a number.")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        form = request.form
        try:
            if form.get("password") != form.get("confirm"):
                raise ValueError("Passwords do not match.")
            create_user(form.get("name", ""), form.get("email", ""), form.get("password", ""))
        except ValueError as error:
            flash(str(error), "danger")
        else:
            flash("Account created. You can log in now.", "success")
            return redirect(url_for("auth.login"))
    return render_template("register.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = db.query_one("SELECT * FROM users WHERE email = ?", (email,))
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            session.clear()
            session["user_id"] = user["user_id"]
            return redirect(url_for("dashboard.index"))
        flash("Wrong email or password.", "danger")
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have logged out.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        form = request.form
        try:
            if form.get("action") == "password":
                if not check_password_hash(g.user["password_hash"], form.get("current", "")):
                    raise ValueError("Current password is wrong.")
                check_password_rules(form.get("password", ""))
                db.execute("UPDATE users SET password_hash = ? WHERE user_id = ?",
                           (generate_password_hash(form["password"]), g.user["user_id"]))
                flash("Password changed.", "success")
            else:
                name = form.get("name", "").strip()
                if not 2 <= len(name) <= 100:
                    raise ValueError("Name must be 2 to 100 characters.")
                budget = to_number(form.get("monthly_budget") or 0, "Monthly budget", 0, 1e7)
                db.execute("UPDATE users SET name = ?, monthly_budget = ? WHERE user_id = ?",
                           (name, budget, g.user["user_id"]))
                check_budget(g.user["user_id"])
                flash("Profile saved.", "success")
        except ValueError as error:
            flash(str(error), "danger")
        return redirect(url_for("auth.profile"))
    return render_template("profile.html")
