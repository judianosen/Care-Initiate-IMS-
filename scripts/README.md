Windows helper scripts

Use these scripts from a PowerShell or cmd.exe prompt to avoid manual quoting issues.

Run in PowerShell (recommended):

    cd C:\Users\Administrator\Desktop\ngo_accounting_v7\scripts
    .\run_windows.ps1

Run in Command Prompt (cmd.exe):

    cd C:\Users\Administrator\Desktop\ngo_accounting_v7\scripts
    run_windows.bat

What they do:
- Start the app server (in a new window)
- Sleep a few seconds for startup
- Call `scripts/invoke_populate.py` to create a sample payroll run
- Call `scripts/fetch_fragment.py` to save the `net-salary` fragment HTML to `scripts/net_salary_fragment.html`

If you prefer to run commands manually, use these exact commands (no nested quotes):

PowerShell:

    cd C:\Users\Administrator\Desktop\ngo_accounting_v7
    Start-Process -FilePath python -ArgumentList "scripts\run_uvicorn_wrapper.py" -WindowStyle Minimized
    Start-Sleep -Seconds 4
    python scripts\invoke_populate.py
    python scripts\fetch_fragment.py

CMD (cmd.exe):

    cd C:\Users\Administrator\Desktop\ngo_accounting_v7
    start "NGO App" cmd /c "python scripts\run_uvicorn_wrapper.py"
    timeout /t 4
    python scripts\invoke_populate.py
    python scripts\fetch_fragment.py

Notes:
- Avoid `python -c "..."` patterns in PowerShell/cmd as they require careful escaping; prefer standalone scripts in `scripts/`.
- If you need to call the admin helper over HTTP, use the GET token method:

  Invoke-RestMethod -Uri 'http://127.0.0.1:8000/admin/create-sample-payroll?token=dev-sample-token&first_name=Auto&last_name=Runner' -Method GET

