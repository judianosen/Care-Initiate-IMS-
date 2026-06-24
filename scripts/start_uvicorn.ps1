Set-StrictMode -Version Latest
Set-Location 'C:\Users\Administrator\Desktop\ngo_accounting_v7'
Write-Host 'Stopping python processes (if any)...'
Get-Process -Name python,python3,py -ErrorAction SilentlyContinue | ForEach-Object {
  try { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue; Write-Host "Stopped PID:$($_.Id)" }
  catch { Write-Host "Failed to stop PID:$($_.Id)" }
}
Start-Sleep -s 1
Write-Host 'Starting uvicorn on 127.0.0.1:8001 (cwd is project folder)'
uvicorn main:app --host 127.0.0.1 --port 8001
