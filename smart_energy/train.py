"""Train and compare the forecasting models.

    python train.py            # uses the Kaggle dataset placed in data/
    python train.py --demo     # synthetic data, only to try the app
    python train.py --data path/to/household_power_consumption.txt
"""
import argparse
import json
import sys
from datetime import datetime

import joblib
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from ml.data_prep import demo_daily, find_dataset, load_daily
from ml.forecaster import INFO_PATH, MODEL_DIR, MODEL_PATH, build_dataset

DATASET_URL = "https://www.kaggle.com/datasets/uciml/electric-power-consumption-data-set"


def score(actual, predicted):
    return {"MAE": round(float(mean_absolute_error(actual, predicted)), 3),
            "RMSE": round(float(np.sqrt(mean_squared_error(actual, predicted))), 3),
            "R2": round(float(r2_score(actual, predicted)), 3)}


def new_models():
    return {
        "Linear Regression": LinearRegression(),
        "Random Forest": RandomForestRegressor(n_estimators=200, min_samples_leaf=4,
                                               random_state=42, n_jobs=1),
        "Gradient Boosting": GradientBoostingRegressor(n_estimators=150, learning_rate=0.03,
                                                       max_depth=2, random_state=42),
    }


def train(daily, source):
    X, ratio, scale, actual, baseline, dates = build_dataset(daily)
    n = len(X)
    if n < 100:
        sys.exit(f"Only {n} usable days found. At least 100 are needed.")
    # time ordered split: 70% train, 15% validation (to pick a model), 15% test
    a, b = int(n * 0.70), int(n * 0.85)

    validation = {}
    for name, model in new_models().items():
        model.fit(X.iloc[:a], ratio[:a])
        validation[name] = score(actual[a:b], model.predict(X.iloc[a:b]) * scale[a:b])
    best = min(validation, key=lambda k: validation[k]["MAE"])

    results = {"Baseline (previous week average)": score(actual[b:], baseline[b:])}
    predictions = {}
    for name, model in new_models().items():
        model.fit(X.iloc[:b], ratio[:b])
        predictions[name] = model.predict(X.iloc[b:]) * scale[b:]
        results[name] = score(actual[b:], predictions[name])
        if name == best:
            chosen = model

    MODEL_DIR.mkdir(exist_ok=True)
    joblib.dump(chosen, MODEL_PATH)
    info = {
        "source": source,
        "trained_on": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "date_range": [str(daily.index.min().date()), str(daily.index.max().date())],
        "usable_days": n, "train_days": a, "validation_days": b - a, "test_days": n - b,
        "best_model": best, "validation": validation, "test": results,
        "chart": {"labels": [str(d.date()) for d in dates[b:]][-60:],
                  "actual": [round(float(v), 2) for v in actual[b:]][-60:],
                  "predicted": [round(float(v), 2) for v in predictions[best]][-60:]},
    }
    INFO_PATH.write_text(json.dumps(info, indent=2))
    return info


def main():
    parser = argparse.ArgumentParser(description="Train the energy forecasting model")
    parser.add_argument("--data", help="path to the dataset file")
    parser.add_argument("--demo", action="store_true", help="use synthetic data")
    args = parser.parse_args()

    if args.demo:
        daily, source = demo_daily(), "demo"
        print("Using SYNTHETIC demo data. Do not report these results as real.")
    else:
        path = args.data or find_dataset()
        if not path:
            sys.exit("Dataset not found.\n"
                     f"1. Download it from {DATASET_URL}\n"
                     "2. Put household_power_consumption.txt (or the zip) in the data/ folder\n"
                     "3. Run: python train.py\n"
                     "To only try the app: python train.py --demo")
        print(f"Reading {path} (this can take a minute)...")
        daily, source = load_daily(path), "kaggle"

    info = train(daily, source)
    print(f"\nDays used: {info['usable_days']}   Test days: {info['test_days']}")
    print(f"{'Model':36}{'MAE':>8}{'RMSE':>8}{'R2':>8}")
    for name, m in info["test"].items():
        print(f"{name:36}{m['MAE']:>8}{m['RMSE']:>8}{m['R2']:>8}")
    print(f"\nSelected on validation data: {info['best_model']}\nSaved to {MODEL_PATH}")


if __name__ == "__main__":
    main()
