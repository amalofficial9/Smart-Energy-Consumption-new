"""Command line helpers.

    python manage.py demo           # demo accounts with SAMPLE data
    python manage.py create-admin   # create your own admin account
"""
import getpass
import random
import sys
from datetime import date, timedelta

import db
from app import create_app
from modules.auth import create_user
from modules.billing import check_budget
from modules.readings import save_reading

DEMO_ACCOUNTS = [("Demo Admin", "admin@example.com", "Admin@123", "admin"),
                 ("Demo User", "demo@example.com", "Demo@1234", "user")]
DEMO_APPLIANCES = [("Air Conditioner", 1500, 4), ("Refrigerator", 150, 24),
                   ("Ceiling Fan", 75, 12), ("Water Heater", 2000, 0.5),
                   ("LED Lights", 60, 6), ("Television", 100, 4)]


def seed_demo():
    for name, email, password, role in DEMO_ACCOUNTS:
        if db.query_one("SELECT user_id FROM users WHERE email = ?", (email,)):
            print(f"{email} already exists, skipped.")
            continue
        uid = create_user(name, email, password, role)
        if role == "user":
            db.execute("UPDATE users SET monthly_budget = ? WHERE user_id = ?", (1500, uid))
            for appliance in DEMO_APPLIANCES:
                db.execute("INSERT INTO appliances (user_id, name, power_watts, hours_per_day) "
                           "VALUES (?, ?, ?, ?)", (uid, *appliance))
            rng = random.Random(7)
            for ago in range(120, 0, -1):
                day = date.today() - timedelta(days=ago)
                units = 9 + (1.8 if day.weekday() >= 5 else 0) + rng.uniform(-1.5, 1.5)
                save_reading(uid, day, round(units, 2), "demo", commit=False)
            db.commit()
            check_budget(uid)
        print(f"Created {role}: {email}  password: {password}")


def create_admin():
    name = input("Name: ")
    email = input("Email: ")
    password = getpass.getpass("Password: ")
    try:
        create_user(name, email, password, "admin")
    except ValueError as error:
        sys.exit(str(error))
    print("Admin account created.")


if __name__ == "__main__":
    commands = {"demo": seed_demo, "create-admin": create_admin}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    with create_app().app_context():
        commands[sys.argv[1]]()
