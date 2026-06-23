# PowerShell helper: starts server then runs populate + fetch without messy quoting
$proj = Split-Path -Parent $PSScriptRoot
Set-Location $proj
Write-Host "Starting server (background)..."
Start-Process -FilePath "python" -ArgumentList "scripts\run_uvicorn_wrapper.py" -WindowStyle Minimized
Write-Host "Waiting 4s for server to start..."
Start-Sleep -Seconds 4
Write-Host "Running populate helper..."
python scripts\invoke_populate.py
Write-Host "Fetching net-salary fragment..."
python scripts\fetch_fragment.py
Write-Host "All done."
