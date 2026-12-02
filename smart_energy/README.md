# Smart Energy Consumption

A web app that records electricity use, shows it in charts, predicts future
consumption with machine learning, estimates the bill and gives saving tips.

**Stack:** HTML, CSS, JavaScript, Bootstrap, Chart.js, Python (Flask), MySQL or
SQLite, pandas, NumPy, scikit-learn.

## 1. Quick start (Windows)

1. Install Python 3.11 or newer (tick "Add Python to PATH").
2. Extract the zip.
3. Add the Kaggle dataset to `data/` (see section 2).
4. Double-click `run_windows.bat` (the first run needs internet).
5. Open http://127.0.0.1:5000

### Manual steps (any system)

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux / macOS: source .venv/bin/activate
pip install -r requirements.txt
python train.py                 # or: python train.py --demo
python manage.py demo           # optional demo accounts and sample data
python app.py
```

### Demo logins (created by `python manage.py demo`)

| Role  | Email             | Password  |
|-------|-------------------|-----------|
| User  | demo@example.com  | Demo@1234 |
| Admin | admin@example.com | Admin@123 |

The demo readings and appliances are made-up sample data. These passwords are
public, so for real use create your own admin with `python manage.py create-admin`
and do not create the demo accounts.

## 2. Dataset (from Kaggle)

**Household Electric Power Consumption**
https://www.kaggle.com/datasets/uciml/electric-power-consumption-data-set

The Kaggle file you downloaded is included as `data/archive.zip` (16 Dec 2006 to 13 Dec 2008,
about 1.05 million minute readings; this copy stops at the 1,048,576-row limit of Excel, so
it is about two years, not the full four). `run_windows.bat` trains on it automatically.
To use the full file instead, replace it and run `python train.py`.

`python train.py --demo` uses randomly generated data so the app can be tried
without the download. The app then shows a warning. **Do not report demo
accuracy figures as project results.**

### How the model works

1. Minute readings of `Global_active_power` (kW) are summed into daily kWh.
   Days with less than 80% of their minutes are left out.
2. Inputs: use 1, 2, 3, 7 and 14 days earlier, 7-day mean, 14-day spread and
   day of the week.
3. Values are divided by the 14-day mean, so the model can be applied to homes
   that use more or less than the home in the dataset.
4. Data is split by date: 70% training, 15% validation, 15% test. Linear
   Regression, Random Forest and Gradient Boosting are compared. The one with the
   lowest validation MAE is refitted on training + validation data.
5. MAE, RMSE and R2 on the test data are compared with a previous-week average.
   See the **Prediction > Model accuracy** page.

Limits: the data comes from one household in France, so accuracy for other homes
is not measured. The accuracy figures are for next-day prediction; 7 and 30 day
forecasts reuse earlier predictions and are less reliable. With fewer than 10
readings in the last 14 days the app uses a simple average.

## 3. Using MySQL 8

SQLite is used by default and needs no setup. To use MySQL:

```sql
CREATE DATABASE smart_energy CHARACTER SET utf8mb4;
```

```bat
pip install -r requirements-mysql.txt
set DB_ENGINE=mysql
set MYSQL_USER=root
set MYSQL_PASSWORD=your_password
python manage.py demo
python app.py
```

(PowerShell: `$env:DB_ENGINE="mysql"`. Linux / macOS: `export DB_ENGINE=mysql`.)
Tables are created automatically from `schema_mysql.sql`. Run the app from the same
window, because these settings last only for that window.

## 4. Modules

| No. | Module                  | Files |
|-----|-------------------------|-------|
| 1   | User management         | `modules/auth.py`, `modules/admin.py` |
| 2   | Appliance management    | `modules/appliances.py` |
| 3   | Energy data input       | `modules/readings.py` |
| 4   | Dashboard and analysis  | `modules/dashboard.py` |
| 5   | Consumption prediction  | `modules/prediction.py`, `ml/`, `train.py` |
| 6   | Billing and alerts      | `modules/billing.py` |
| 7   | Tips and reports        | `modules/reports.py` |

Other files: `app.py` (start point), `db.py` and `schema*.sql` (database),
`config.py` (settings), `templates/` and `static/` (screens).

## 5. CSV upload format

```
date,units_kwh
2026-11-01,9.4
2026-11-02,10.1
```

Dates may be `YYYY-MM-DD` or `DD/MM/YYYY`. `units_kwh` is the energy used that day,
not the meter's running total. If any row is wrong, nothing is imported.
A larger example is in `data/sample_readings.csv`.

## 6. Notes

- The bill uses **sample** tariff slabs. Log in as admin and enter the current
  rates from your electricity board. Fixed charges and duty are not included.
- Appliance figures are estimates from wattage and hours.
- Charts use Chart.js from the internet. Offline, a simple built-in chart is shown.
- Passwords are stored hashed, forms are protected against CSRF, and users can
  reach only their own data. This runs a development server; it is not set up for
  public hosting.

## 7. Tests

```bash
pip install pytest
python -m pytest -q
```

## 8. Acknowledgements

- Dataset: G. Hebrail and A. Berard, *Individual Household Electric Power
  Consumption*, UCI Machine Learning Repository, mirrored on Kaggle by UCI.
  Check the dataset page for its licence terms.
- Bootstrap 5.3.2 with the Bootswatch Cerulean theme (MIT licence).
- Chart.js 4.4.1 (MIT licence).
- Flask, pandas, NumPy, scikit-learn, joblib, PyMySQL.
- Code written with help from an AI assistant (Claude).
