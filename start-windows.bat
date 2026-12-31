@echo off
rem Startet KIMS-F14 ohne Docker und ohne Portal, nur auf diesem Rechner erreichbar.
rem Alles bleibt in diesem Ordner: Python-Pakete in .venv, Daten in data. Stoppen: Strg+C oder Fenster schliessen.
setlocal
cd /d "%~dp0"
rem Eigene Einstellungen nur fuer diesen Rechner, zum Beispiel DATASETS_TOKEN: data\local.env, je Zeile NAME=Wert.
if exist data\local.env for /f "usebackq eol=# tokens=1,* delims==" %%a in ("data\local.env") do set "%%a=%%b"
if "%APP_PORT%"=="" set APP_PORT=8780
if not exist .venv\Scripts\python.exe (
  py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))" 2>nul && (py -3 -m venv .venv) || (python -c "import sys; sys.exit(sys.version_info < (3, 12))" 2>nul && python -m venv .venv)
)
if not exist .venv\Scripts\python.exe (
  echo Python 3.12 oder neuer fehlt. Download: https://www.python.org/downloads/
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m pip install --quiet --disable-pip-version-check -r app\requirements.txt || (pause & exit /b 1)
set LOCAL_USER=lokal
set DATA_DIR=%~dp0data
echo.
echo KIMS-F14 laeuft gleich unter http://localhost:%APP_PORT%
cd app
..\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port %APP_PORT%
pause
