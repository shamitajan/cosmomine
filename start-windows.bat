@echo off
rem First run: creates a private Python environment and installs the pinned packages. Later runs: just starts.
cd /d "%~dp0"
if not exist .venv\Scripts\cosmomine.exe (
  py -3 -m venv .venv || goto :failed
  .venv\Scripts\python -m pip install --require-hashes -r requirements.lock || goto :failed
  .venv\Scripts\python -m pip install --no-deps . || goto :failed
)
.venv\Scripts\cosmomine serve
goto :eof
:failed
echo.
echo Setup did not finish. COSMOMINE needs Python 3.11 or newer from https://www.python.org/downloads/ and internet access for this first run.
pause
exit /b 1
