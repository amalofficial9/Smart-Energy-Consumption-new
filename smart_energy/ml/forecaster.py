"""Feature engineering and forecasting shared by training and the web app.

All consumption values are divided by the mean of the previous 14 days before
they reach the model. The model therefore learns the *shape* of usage and can
be applied to a home that uses more or less energy than the training home.
"""
import json
from datetime import timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

WINDOW = 14
MODEL_DIR = Path(__file__).resolve().parent.parent / "models"
MODEL_PATH = MODEL_DIR / "model.joblib"
INFO_PATH = MODEL_DIR / "model_info.json"
FEATURES = ["lag_1", "lag_2", "lag_3", "lag_7", "lag_14", "mean_7", "std_14"] + \
           [f"dow_{i}" for i in range(7)]


def make_features(history, target_date):
    """history: the 14 daily values before target_date, oldest first."""
    scale = float(np.mean(history))
    h = np.asarray(history, dtype=float) / scale
    row = [h[-1], h[-2], h[-3], h[-7], h[-14], h[-7:].mean(), h.std()]
    row += [1.0 if target_date.weekday() == i else 0.0 for i in range(7)]
    return row, scale


def build_dataset(daily):
    """Create (X, y_ratio, scale, y_kwh, baseline_kwh, dates) from a daily series."""
    X, ratios, scales, actual, baseline, dates = [], [], [], [], [], []
    values = daily.to_numpy(dtype=float)
    for i in range(WINDOW, len(values)):
        window = values[i - WINDOW:i]
        target = values[i]
        if np.isnan(window).any() or np.isnan(target) or window.mean() <= 0:
            continue
        row, scale = make_features(window, daily.index[i])
        X.append(row)
        ratios.append(target / scale)
        scales.append(scale)
        actual.append(target)
        baseline.append(window[-7:].mean())
        dates.append(daily.index[i])
    return (pd.DataFrame(X, columns=FEATURES), np.array(ratios), np.array(scales),
            np.array(actual), np.array(baseline), dates)


def load_info():
    if INFO_PATH.exists():
        return json.loads(INFO_PATH.read_text())
    return None


def _load_model():
    if not MODEL_PATH.exists():
        return None
    try:
        return joblib.load(MODEL_PATH)
    except Exception:  # e.g. saved by a different scikit-learn version
        return None


def forecast(readings, days=30):
    """Forecast daily use.

    readings: list of (date, units_kwh) sorted by date, one entry per date.
    Returns dict(method, note, points=[(date, kwh)]) or None if there is no data.
    """
    if not readings:
        return None
    series = pd.Series([float(u) for _, u in readings],
                       index=pd.to_datetime([d for d, _ in readings]))
    last = series.index[-1]
    full = series.asfreq("D")
    recent = full.iloc[-WINDOW:]
    model = _load_model()

    reason = None
    if len(full) < WINDOW or recent.count() < 10:
        reason = "at least 10 readings in the last 14 days are needed"
    elif model is None:
        reason = "the model has not been trained yet (run train.py)"
    elif series.iloc[-WINDOW:].sum() <= 0:
        reason = "recent readings are all zero"

    if reason:
        average = float(series.iloc[-7:].mean())
        points = [((last + timedelta(days=i)).date(), average) for i in range(1, days + 1)]
        return {"method": "Simple average", "points": points,
                "note": f"Average of your latest readings is used because {reason}."}

    history = full.interpolate().bfill().iloc[-WINDOW:].tolist()
    base = float(np.mean(history))
    points = []
    for i in range(1, days + 1):
        day = last + timedelta(days=i)
        row, scale = make_features(history[-WINDOW:], day)
        if scale <= 0:
            value = 0.0
        else:
            ratio = float(model.predict(pd.DataFrame([row], columns=FEATURES))[0])
            value = ratio * scale
        # keep long recursive forecasts within a sensible range of recent usage
        value = float(np.clip(value, 0.3 * base, 2.0 * base))
        history.append(value)
        points.append((day.date(), value))
    info = load_info() or {}
    return {"method": info.get("best_model", "Machine learning model"), "points": points,
            "note": "Forecast from the trained model using your last 14 days."}
