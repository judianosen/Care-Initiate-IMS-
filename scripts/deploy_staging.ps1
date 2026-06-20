<#
.SYNOPSIS
One-click deploy script (PowerShell) for staging/local.

Set variables at top or pass via environment before running. Supports SQLite and Postgres.
#>

param(
  [switch]$DryRun,
  [switch]$AutoConfirm
)

# Configuration - override via environment variables
$DEPLOY_HOST = $env:DEPLOY_HOST
$DEPLOY_USER = if ($env:DEPLOY_USER) { $env:DEPLOY_USER } else { 'deploy' }
$APP_DIR = if ($env:APP_DIR) { $env:APP_DIR } else { 'C:\srv\ngo_accounting_v7' }
$BRANCH = if ($env:BRANCH) { $env:BRANCH } else { 'fix/payroll' }
$SERVICE_NAME = if ($env:SERVICE_NAME) { $env:SERVICE_NAME } else { 'ngo_accounting' }
$DB_TYPE = if ($env:DB_TYPE) { $env:DB_TYPE } else { 'sqlite' } # 'postgres' or 'sqlite'

Write-Host "Deploy summary: host=$DEPLOY_HOST, user=$DEPLOY_USER, dir=$APP_DIR, branch=$BRANCH, db=$DB_TYPE"
# Support DRY_RUN and AUTO_CONFIRM via switches or env vars
$DRY_RUN = if ($DryRun) { '1' } elseif ($env:DRY_RUN) { $env:DRY_RUN } else { '0' }
$AUTO_CONFIRM = if ($AutoConfirm) { '1' } elseif ($env:AUTO_CONFIRM) { $env:AUTO_CONFIRM } else { '0' }
if ($AUTO_CONFIRM -eq '1') { $c = 'y' }
else {
  if ($DRY_RUN -eq '1') { Write-Host "DRY_RUN=1 — script will only print planned actions. Set AUTO_CONFIRM=1 to skip this prompt." }
  $c = Read-Host 'Continue? (y/N)'
}
if ($c -ne 'y' -and $c -ne 'Y') { Write-Host 'Aborted'; exit 1 }

if ($DB_TYPE -eq 'postgres') {
    if (-not $env:PGPASSWORD) { Write-Error 'Set PGPASSWORD in env for pg_dump/psql'; exit 2 }
    $dump = "/tmp/${env:PG_NAME}_backup_$(Get-Date -Format yyyyMMddHHmm).dump"
    Write-Host "Creating Postgres dump to $dump"
    & pg_dump -h $env:PG_HOST -U $env:PG_USER -d $env:PG_NAME -Fc -f $dump
} else {
    Write-Host 'SQLite backup (copying database.db)'
    if (-not $DEPLOY_HOST) { Copy-Item -Path .\database.db -Destination ("database.db.bak_$(Get-Date -Format yyyyMMddHHmm)") }
    else { ssh $DEPLOY_USER@$DEPLOY_HOST "cp $APP_DIR/database.db $APP_DIR/database.db.bak_$(Get-Date -Format yyyyMMddHHmm)" }
}

function Run-Remote($cmd) {
    if (-not $DEPLOY_HOST) { iex $cmd } else { ssh $DEPLOY_USER@$DEPLOY_HOST $cmd }
}

$remoteScript = @'
set -e
cd "$APP_DIR"
git fetch origin
git checkout "$BRANCH" || git checkout -b "$BRANCH" origin/"$BRANCH"
git pull --ff-only origin "$BRANCH"
python3 -m venv .venv || true
source .venv/bin/activate
pip install --upgrade pip
if [ -f requirements.txt ]; then pip install -r requirements.txt; fi
if command -v systemctl >/dev/null 2>&1; then sudo systemctl stop "$SERVICE_NAME" || true; fi
if [ "$DB_TYPE" = "postgres" ]; then
  PGPASSWORD="$env:PGPASSWORD" psql "postgresql://$env:PG_USER@$env:PG_HOST:$env:PG_PORT/$env:PG_NAME" -f migrations/0001_add_payroll_columns.sql
else
  python3 tools/apply_sqlite_payroll_migration.py
fi
if command -v systemctl >/dev/null 2>&1; then sudo systemctl start "$SERVICE_NAME" || true; fi
python3 tools/smoke_payroll_tests.py
$remoteScriptEnd = '@'
@'
if ($DRY_RUN -eq '1') {
  Write-Host "DRY_RUN=1 — planned remote commands:" -ForegroundColor Yellow
  Write-Host $remoteScript
  Write-Host "(End of DRY_RUN output)"
  exit 0
}

Run-Remote $remoteScript

Write-Host 'Deploy completed.'
