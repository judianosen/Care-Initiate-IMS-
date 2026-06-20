@echo off
REM Run import test and then start uvicorn if import OK
C:\Users\Administrator\AppData\Local\Programs\Python\Python313\python.exe import_main_test.py
IF %ERRORLEVEL% NEQ 0 (
  echo Import failed, not starting server.
  exit /b %ERRORLEVEL%
)
C:\Users\Administrator\AppData\Local\Programs\Python\Python313\python.exe -m uvicorn main:app --port 8000
