#!/usr/bin/env bash
# One-click deploy script for staging
# Usage: set env vars below or pass them on the command line, then run this script.
# Supports local deployments (DEPLOY_HOST empty) or remote via SSH (DEPLOY_HOST=host).

set -euo pipefail

# Optional automation flags:
# - DRY_RUN=1 will print actions without executing
# - AUTO_CONFIRM=1 will skip the interactive prompt and proceed
DRY_RUN="${DRY_RUN:-0}"
AUTO_CONFIRM="${AUTO_CONFIRM:-0}"

# Configuration (override with environment variables or export before running)
DEPLOY_HOST="${DEPLOY_HOST:-}"
DEPLOY_USER="${DEPLOY_USER:-deploy}"
APP_DIR="${APP_DIR:-/srv/ngo_accounting_v7}"
BRANCH="${BRANCH:-fix/payroll}"
SERVICE_NAME="${SERVICE_NAME:-ngo_accounting}"
DB_TYPE="${DB_TYPE:-sqlite}"   # 'postgres' or 'sqlite'

# Postgres connection (only needed when DB_TYPE=postgres)
PG_USER="${PG_USER:-postgres}"
PG_HOST="${PG_HOST:-localhost}"
PG_PORT="${PG_PORT:-5432}"
PG_NAME="${PG_NAME:-ngo_db}"
# PGPASSWORD should be provided in env for non-interactive runs

SMOKE_CMD="python tools/smoke_payroll_tests.py"

run_remote() {
  if [ "$DRY_RUN" = "1" ]; then
    echo "[DRY_RUN] Would run: $1"
    return 0
  fi
  if [ -z "$DEPLOY_HOST" ]; then
    bash -lc "$1"
  else
    ssh ${DEPLOY_USER}@${DEPLOY_HOST} "$1"
  fi
}

echo "Deploy summary: host=${DEPLOY_HOST:-local}, user=${DEPLOY_USER}, dir=${APP_DIR}, branch=${BRANCH}, db=${DB_TYPE}"
read -p "Continue? [y/N] " -r CONT
if [[ "$CONT" != "y" && "$CONT" != "Y" ]]; then
    echo "Aborted by user"
    exit 1
fi

echo "--- Preparing backup ---"
if [ "$DB_TYPE" = "postgres" ]; then
    echo "Creating Postgres dump..."
    BACKUP_FILE="/tmp/${PG_NAME}_backup_$(date +%Y%m%d%H%M).dump"
    if [ -z "${PGPASSWORD:-}" ]; then
        echo "Please set PGPASSWORD environment variable for pg_dump" >&2
        exit 2
    fi
    PGPASSWORD="$PGPASSWORD" pg_dump -h "$PG_HOST" -U "$PG_USER" -d "$PG_NAME" -Fc -f "$BACKUP_FILE"
    echo "Backup saved to $BACKUP_FILE"
else
    echo "SQLite backup (copying database.db)..."
    if [ -z "$DEPLOY_HOST" ]; then
        cp database.db "database.db.bak_$(date +%Y%m%d%H%M)"
        echo "Local copy saved"
    else
        ssh ${DEPLOY_USER}@${DEPLOY_HOST} "cp ${APP_DIR}/database.db ${APP_DIR}/database.db.bak_$(date +%Y%m%d%H%M)"
        echo "Remote copy saved"
    fi
fi

echo "--- Deploying code ---"
REMOTE_CMDS=$(cat <<'EOF'
set -e
cd "${APP_DIR}"
git fetch origin
git checkout "${BRANCH}" || git checkout -b "${BRANCH}" origin/"${BRANCH}"
git pull --ff-only origin "${BRANCH}"

# Ensure virtualenv and dependencies
python3 -m venv .venv || true
source .venv/bin/activate
pip install --upgrade pip
if [ -f requirements.txt ]; then
  pip install -r requirements.txt
fi

# Stop service if present
if command -v systemctl >/dev/null 2>&1; then
  sudo systemctl stop "${SERVICE_NAME}" || true
fi

# Apply DB migrations
if [ "${DB_TYPE}" = "postgres" ]; then
  if [ -z "${PGPASSWORD:-}" ]; then
    echo "PGPASSWORD not set; cannot run psql non-interactively" >&2
    exit 3
  fi
  PGPASSWORD="$PGPASSWORD" psql "postgresql://${PG_USER}@${PG_HOST}:${PG_PORT}/${PG_NAME}" -f migrations/0001_add_payroll_columns.sql
else
  python3 tools/apply_sqlite_payroll_migration.py
fi

# Start service (or run uvicorn for a manual check)
if command -v systemctl >/dev/null 2>&1; then
  sudo systemctl start "${SERVICE_NAME}" || true
fi

# Run smoke tests
python3 -m pip install --upgrade pip
python3 tools/smoke_payroll_tests.py
EOF
)

# Replace variables in the here-doc with actual values for remote execution
REMOTE_CMDS_EVAL=$(echo "$REMOTE_CMDS" | sed "s|\$\{APP_DIR\}|${APP_DIR}|g" | sed "s|\$\{BRANCH\}|${BRANCH}|g" | sed "s|\$\{SERVICE_NAME\}|${SERVICE_NAME}|g" | sed "s|\$\{DB_TYPE\}|${DB_TYPE}|g" | sed "s|\$\{PG_USER\}|${PG_USER}|g" | sed "s|\$\{PG_HOST\}|${PG_HOST}|g" | sed "s|\$\{PG_PORT\}|${PG_PORT}|g" | sed "s|\$\{PG_NAME\}|${PG_NAME}|g")

echo "--- Executing deploy commands (${DEPLOY_HOST:-local}) ---"
run_remote "$REMOTE_CMDS_EVAL"

echo "Deploy completed. Check logs/app.log for errors and the smoke test output above."
