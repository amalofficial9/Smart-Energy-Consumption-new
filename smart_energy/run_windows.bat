@echo off
cd /d "%~dp0"
if not exist .venv ( python -m venv .venv || goto :error )
call .venv\Scripts\activate.bat || goto :error
pip install -r requirements.txt || goto :error
set DATASET=
if exist data\archive.zip set DATASET=1
if exist data\household_power_consumption.txt set DATASET=1
if exist data\household_power_consumption.zip set DATASET=1
if exist data\household_power_consumption.csv set DATASET=1
if defined DATASET (
    python train.py || goto :error
) else (
    if not exist models\model.joblib ( python train.py --demo || goto :error )
)
python manage.py demo || goto :error
echo.
echo Open http://127.0.0.1:5000 in your browser. Press Ctrl+C to stop.
python app.py
goto :eof
:error
echo.
echo Setup failed. Read the message above.
pause
