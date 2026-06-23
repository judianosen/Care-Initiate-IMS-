@echo off
REM Run server in a new window, then run populate and fetch scripts from project root
cd /d %~dp0\..
REM Start the server in a new window so it doesn't block this script
start "NGO App" cmd /c "python scripts\run_uvicorn_wrapper.py"
echo Waiting for server to initialize...
timeout /t 4 /nobreak >nul
echo Creating sample payroll run (invoke_populate)...
python scripts\invoke_populate.py
echo Fetching net-salary fragment...
python scripts\fetch_fragment.py
echo Done.
pause
