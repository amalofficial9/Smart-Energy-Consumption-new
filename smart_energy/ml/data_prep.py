"""Load the Kaggle / UCI household power file and turn it into daily kWh totals."""
from pathlib import Path

import numpy as np
import pandas as pd

MINUTES_PER_DAY = 1440
MIN_COVERAGE = 0.8  # a day needs at least 80% of its minutes to be used

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CANDIDATES = ("household_power_consumption.txt", "household_power_consumption.zip",
              "archive.zip", "household_power_consumption.csv")


def find_dataset():
    """Return the path of the dataset inside data/, or None."""
    for name in CANDIDATES:
        path = DATA_DIR / name
        if path.exists():
            return path
    return None


def load_daily(path, chunksize=200_000):
    """Read minute readings in chunks and return a daily kWh series.

    Global_active_power is the average power in kW during one minute, so
    energy for a day (kWh) = sum of the readings / 60. Days with missing
    minutes are scaled up; days below MIN_COVERAGE become NaN.
    """
    sums, counts = [], []
    sep = _detect_separator(path)
    reader = pd.read_csv(path, sep=sep, usecols=["Date", "Global_active_power"],
                         na_values=["?"], dtype={"Date": str}, chunksize=chunksize,
                         low_memory=False)
    for chunk in reader:
        power = pd.to_numeric(chunk["Global_active_power"], errors="coerce")
        grouped = power.groupby(chunk["Date"])
        sums.append(grouped.sum(min_count=1))
        counts.append(grouped.count())
    total = pd.concat(sums).groupby(level=0).sum(min_count=1)
    count = pd.concat(counts).groupby(level=0).sum()

    daily = (total / 60.0) * (MINUTES_PER_DAY / count.replace(0, np.nan))
    daily[count < MIN_COVERAGE * MINUTES_PER_DAY] = np.nan
    daily.index = pd.to_datetime(daily.index, format="%d/%m/%Y")
    daily = daily.sort_index().asfreq("D")
    daily.name = "units_kwh"
    return daily


def _detect_separator(path):
    """The Kaggle file uses ';'. A comma separated copy is also accepted."""
    head = pd.read_csv(path, sep="\x01", nrows=0, engine="python").columns[0]
    return ";" if ";" in head else ","


def demo_daily(days=1460, seed=42):
    """Synthetic daily data. ONLY for trying the app without the real dataset."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2022-01-01", periods=days, freq="D")
    weekend = np.where(dates.dayofweek >= 5, 1.8, 0.0)
    season = 2.0 * np.sin(2 * np.pi * dates.dayofyear / 365.25)
    values = 9.0 + weekend + season + rng.normal(0, 1.1, days)
    return pd.Series(np.clip(values, 1, None), index=dates, name="units_kwh")
