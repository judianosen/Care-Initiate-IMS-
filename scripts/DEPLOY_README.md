# One-click Deploy - Staging Runbook

This folder contains `deploy_staging.sh` and `deploy_staging.ps1` — one-click deploy helpers for staging/local.

Quick summary
- `deploy_staging.sh` — Bash script for Linux/macOS (supports remote SSH deploy).
- `deploy_staging.ps1` — PowerShell script for Windows or PowerShell Core environments.
- Both scripts: backup DB, checkout branch, install deps, apply migrations, restart service, run smoke tests.

Environment variables
- `DEPLOY_HOST` — remote host (optional). If empty, runs locally.
- `DEPLOY_USER` — user for SSH (default: `deploy`).
- `APP_DIR` — application directory on remote host (default: `/srv/ngo_accounting_v7`).
- `BRANCH` — git branch to deploy (default: `fix/payroll`).
- `SERVICE_NAME` — systemd/service to stop/start (default: `ngo_accounting`).
- `DB_TYPE` — `postgres` or `sqlite` (default: `sqlite`).
- Postgres specific: `PG_USER`, `PG_HOST`, `PG_PORT`, `PG_NAME`, `PGPASSWORD` (must be set for non-interactive runs).

Automation flags
- `DRY_RUN=1` — print actions without executing them.
- `AUTO_CONFIRM=1` — skip interactive confirmation prompt.

Examples

Local dry-run (bash):
```bash
cd /srv/ngo_accounting_v7
DRY_RUN=1 AUTO_CONFIRM=1 bash scripts/deploy_staging.sh
```

Local full deploy (bash):
```bash
AUTO_CONFIRM=1 bash scripts/deploy_staging.sh
```

Remote deploy via SSH:
```bash
DEPLOY_HOST=staging.example.com DEPLOY_USER=deployer AUTO_CONFIRM=1 bash scripts/deploy_staging.sh
```

SQLite migration helper
- The script will automatically run `python3 tools/apply_sqlite_payroll_migration.py` when `DB_TYPE=sqlite`.

Postgres migration
- The script runs `migrations/0001_add_payroll_columns.sql` against Postgres. Ensure `PGPASSWORD` is set.

Rollback
- If migration or deploy fails, restore the DB from the created backup file (for Postgres use `pg_restore`, for SQLite copy the `.bak` file back).

Notes
- The scripts are intended for staging and require appropriate SSH access and permissions. Review before running in production.
