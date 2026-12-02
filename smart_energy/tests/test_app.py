"""Automated tests.  Run:  python -m pytest -q"""
import io
import re
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402
import ml.forecaster as forecaster  # noqa: E402
import train  # noqa: E402
from app import create_app  # noqa: E402
from ml.data_prep import demo_daily, load_daily  # noqa: E402
from modules.admin import parse_slabs  # noqa: E402
from modules.auth import create_user  # noqa: E402
from modules.billing import estimate_bill  # noqa: E402
from modules.reports import APPLIANCE_ADVICE, matches  # noqa: E402

SLABS = [{"min_units": 0, "max_units": 100, "rate_per_unit": 4.0},
         {"min_units": 100, "max_units": 200, "rate_per_unit": 5.5},
         {"min_units": 200, "max_units": None, "rate_per_unit": 7.0}]


@pytest.fixture(autouse=True)
def temp_model(tmp_path, monkeypatch):
    """Tests never touch the real trained model."""
    for module in (forecaster, train):
        monkeypatch.setattr(module, "MODEL_PATH", tmp_path / "model.joblib")
        monkeypatch.setattr(module, "INFO_PATH", tmp_path / "info.json")
    monkeypatch.setattr(train, "MODEL_DIR", tmp_path)


@pytest.fixture
def app(tmp_path):
    return create_app({"DB_ENGINE": "sqlite", "SQLITE_PATH": str(tmp_path / "t.db"),
                       "SECRET_KEY": "test", "TESTING": True})


class Browser:
    def __init__(self, app):
        self.c = app.test_client()

    def get(self, url):
        return self.c.get(url, follow_redirects=True)

    def post(self, url, data=None, page="/login"):
        self.c.get(page, follow_redirects=True)
        with self.c.session_transaction() as s:
            token = s.get("csrf", "")
        return self.c.post(url, data={**(data or {}), "csrf_token": token},
                           follow_redirects=True)

    def login(self, email, password="Secret123"):
        return self.post("/login", {"email": email, "password": password})


def make_user(app, email="a@x.com", role="user"):
    with app.app_context():
        return create_user("Tester", email, "Secret123", role)


def rows(app, sql, params=()):
    with app.app_context():
        return db.query(sql, params)


@pytest.fixture
def user(app):
    uid = make_user(app)
    browser = Browser(app)
    browser.login("a@x.com")
    browser.uid = uid
    return browser


def add_days(browser, n, units=10):
    lines = ["date,units_kwh"] + [f"{date.today() - timedelta(days=i)},{units + i % 3}"
                                  for i in range(n, 0, -1)]
    return upload(browser, "\n".join(lines))


def upload(browser, text, name="d.csv"):
    return browser.post("/readings/upload", {"file": (io.BytesIO(text.encode()), name)})


def test_register_login_logout(app):
    b = Browser(app)
    form = {"name": "Amal", "email": "N@x.com", "password": "Secret123", "confirm": "Secret123"}
    assert b"Account created" in b.post("/register", form).data
    assert b"already registered" in b.post("/register", form).data
    assert b"Wrong email or password" in b.login("n@x.com", "bad").data
    assert b"Dashboard" in b.login("n@x.com").data
    stored = rows(app, "SELECT password_hash, role FROM users")[0]
    assert "Secret123" not in stored["password_hash"] and stored["role"] == "user"
    assert b"logged out" in b.post("/logout", page="/dashboard").data
    assert b"Please log in" in b.get("/dashboard").data


def test_weak_password_and_csrf(app):
    b = Browser(app)
    bad = {"name": "Amal", "email": "n@x.com", "password": "short", "confirm": "short"}
    assert b"at least 8" in b.post("/register", bad).data
    assert b.c.post("/login", data={"email": "a", "password": "b"}).status_code == 400


def test_every_page_opens_empty_and_with_data(user):
    pages = ["/dashboard", "/appliances/", "/readings/", "/prediction/", "/prediction/model",
             "/bill", "/alerts", "/tips", "/report", "/profile", "/readings/sample.csv"]
    for url in pages:
        assert user.get(url).status_code == 200, url
    add_days(user, 40)
    user.post("/appliances/", {"name": "Fan", "power_watts": 75, "hours_per_day": 10})
    for url in pages + ["/readings/?page=2", "/prediction/?days=7"]:
        assert user.get(url).status_code == 200, url


def test_appliances_crud_and_ownership(app, user):
    r = user.post("/appliances/", {"name": "AC", "power_watts": 1500, "hours_per_day": 4})
    assert b"180.0" in r.data
    assert b"between 0 and 24" in user.post(
        "/appliances/", {"name": "Bad", "power_watts": 10, "hours_per_day": 30}).data
    assert b"between" in user.post(
        "/appliances/", {"name": "Bad", "power_watts": "nan", "hours_per_day": 1}).data
    item = rows(app, "SELECT * FROM appliances")[0]["appliance_id"]
    make_user(app, "b@x.com")
    other = Browser(app)
    other.login("b@x.com")
    assert other.get(f"/appliances/{item}/edit").status_code == 404
    assert other.post(f"/appliances/{item}/delete").status_code == 404
    user.post(f"/appliances/{item}/edit", {"name": "AC2", "power_watts": 1000, "hours_per_day": 2})
    assert rows(app, "SELECT name FROM appliances")[0]["name"] == "AC2"
    user.post(f"/appliances/{item}/delete")
    assert rows(app, "SELECT * FROM appliances") == []


def test_manual_reading_updates_same_date(app, user):
    today = date.today().isoformat()
    user.post("/readings/", {"reading_date": today, "units_kwh": 5})
    user.post("/readings/", {"reading_date": today, "units_kwh": 8})
    assert [r["units_kwh"] for r in rows(app, "SELECT units_kwh FROM readings")] == [8]
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert b"future" in user.post("/readings/", {"reading_date": tomorrow, "units_kwh": 1}).data


@pytest.mark.parametrize("text,message", [
    ("day,value\n1,2", b"must contain the columns"),
    ("date,units_kwh\n2025-01-01,5\nbad,3", b"Line 3"),
    ("date,units_kwh\n2025-01-01,-4", b"between 0 and 1000"),
    ("date,units_kwh\n2025-01-01,4\n01/01/2025,5", b"more than once"),
    ("date,units_kwh\n2025-01-01", b"missing"),
    ("date,units_kwh\n", b"no data rows"),
])
def test_bad_csv_imports_nothing(app, user, text, message):
    assert message in upload(user, text).data
    assert rows(app, "SELECT * FROM readings") == []


def test_good_csv_and_wrong_type(app, user):
    assert b"Imported 2" in upload(user, "﻿Date,Units_kWh\n01/01/2025,4\n2025-01-02,5\n").data
    assert b"Choose a .csv" in upload(user, "x", "a.txt").data
    assert len(rows(app, "SELECT * FROM readings")) == 2


def test_slab_bill():
    assert estimate_bill(0, SLABS) == 0
    assert estimate_bill(100, SLABS) == 400
    assert estimate_bill(250, SLABS) == 400 + 550 + 350
    assert parse_slabs(["100", ""], ["4", "6"]) == [(0.0, 100.0, 4.0), (100.0, None, 6.0)]
    for limits, rates in ((["100"], ["4"]), (["100", "50", ""], ["1", "2", "3"])):
        with pytest.raises(ValueError):
            parse_slabs(limits, rates)


def test_budget_alert_created_once(app, user):
    user.post("/profile", {"action": "details", "name": "Tester", "monthly_budget": 10},
              page="/profile")
    today = date.today().isoformat()
    for units in (20, 25):
        user.post("/readings/", {"reading_date": today, "units_kwh": units})
    alerts = rows(app, "SELECT * FROM alerts")
    assert len(alerts) == 1 and "exceeded" in alerts[0]["message"]
    assert "Rs. 100.00" in alerts[0]["message"]  # updated to the latest figure
    user.post("/alerts/read", page="/alerts")
    assert rows(app, "SELECT is_read FROM alerts")[0]["is_read"] == 1


def test_near_budget_alert(app, user):
    # 20 units at the sample rate of 4 = Rs. 80, which is 89% of Rs. 90
    user.post("/profile", {"action": "details", "name": "Tester", "monthly_budget": 90},
              page="/profile")
    user.post("/readings/", {"reading_date": date.today().isoformat(), "units_kwh": 20})
    assert "Nearing" in rows(app, "SELECT message FROM alerts")[0]["message"]


def test_prediction_average_then_model(app, user):
    add_days(user, 5)
    page = user.get("/prediction/").data
    assert b"Simple average" in page
    train.train(demo_daily(500), "demo")
    add_days(user, 30)
    page = user.get("/prediction/?days=7").data
    assert b"Simple average" not in page and b"trained model" in page
    user.post("/prediction/", {"days": 7}, page="/prediction/")
    saved = rows(app, "SELECT * FROM predictions")[0]
    assert 40 < saved["predicted_kwh"] < 120 and saved["estimated_cost"] > 0
    assert b"synthetic" in user.get("/prediction/model").data


def test_forecast_follows_user_scale():
    train.train(demo_daily(500), "demo")
    for level in (2, 60):
        data = [(date(2025, 1, 1) + timedelta(days=i), level) for i in range(30)]
        values = [v for _, v in forecaster.forecast(data, 30)["points"]]
        assert len(values) == 30 and 0.7 * level < np.mean(values) < 1.3 * level


def test_report_and_csv(user):
    add_days(user, 10)
    assert b"Total:" in user.get("/report").data
    r = user.get("/report?format=csv")
    assert r.mimetype == "text/csv" and len(r.data.decode().strip().splitlines()) == 11
    assert b"Start date" in user.get("/report?start=2025-02-01&end=2025-01-01").data


def test_tip_matching():
    ac, washer = APPLIANCE_ADVICE[0][0], APPLIANCE_ADVICE[-1][0]
    assert matches("Bedroom AC", ac)
    assert not matches("Washing Machine", ac) and matches("Washing Machine", washer)


def test_tip_savings_match_hours(user):
    for name, watts, hours in (("Geyser", 2000, 0.5), ("Fridge", 150, 24)):
        user.post("/appliances/", {"name": name, "power_watts": watts, "hours_per_day": hours})
    page = user.get("/tips").data
    assert b"by 0.5 hour(s) a day saves about 30.0 kWh" in page
    assert page.count(b"saves about") == 1


def test_names_are_escaped(user):
    r = user.post("/appliances/", {"name": "</script><b>x", "power_watts": 5, "hours_per_day": 1})
    assert b"</script><b>x" not in r.data


def test_admin(app, user):
    assert user.get("/admin/users").status_code == 403
    assert user.get("/admin/tariffs").status_code == 403
    add_days(user, 3)
    make_user(app, "admin@x.com", "admin")
    boss = Browser(app)
    boss.login("admin@x.com")
    assert b"a@x.com" in boss.get("/admin/users").data
    r = boss.post("/admin/tariffs", {"max_units": ["50", ""], "rate": ["1", "2"]},
                  page="/admin/tariffs")
    assert b"saved" in r.data and len(rows(app, "SELECT * FROM tariffs")) == 2
    boss.post(f"/admin/users/{user.uid}/role", {"role": "admin"}, page="/admin/users")
    assert rows(app, "SELECT role FROM users WHERE user_id = ?", (user.uid,))[0]["role"] == "admin"
    boss.post(f"/admin/users/{user.uid}/delete", page="/admin/users")
    assert rows(app, "SELECT * FROM readings") == []
    assert b"logged out" not in user.get("/dashboard").data
    assert b"Please log in" in user.get("/dashboard").data


@pytest.mark.parametrize("zipped", [False, True])
def test_kaggle_file_format(tmp_path, zipped):
    stamps = pd.date_range("2007-01-01", periods=3 * 1440, freq="min")
    frame = pd.DataFrame({"Date": [f"{t.day}/{t.month}/{t.year}" for t in stamps],
                          "Time": stamps.strftime("%H:%M:%S"),
                          "Global_active_power": "1.000", "Voltage": "240"})
    frame.loc[1440:2000, "Global_active_power"] = "?"          # day 2: too many gaps
    frame.loc[2880:2890, "Global_active_power"] = "?"          # day 3: few gaps
    path = tmp_path / "household_power_consumption.txt"
    frame.to_csv(path, sep=";", index=False)
    if zipped:
        archive = tmp_path / "archive.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.write(path, path.name)
        path = archive
    daily = load_daily(path, chunksize=1000)   # chunks cut across days
    assert daily.iloc[0] == pytest.approx(24)
    assert np.isnan(daily.iloc[1])
    assert daily.iloc[2] == pytest.approx(24)
