-- Migration: add payroll columns used by templates and processing
-- Non-destructive: only add columns if they do not already exist.

-- Postgres (run as a superuser or DB owner):
-- This block checks information_schema and adds missing columns.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'payroll_details' AND column_name = 'gross_pay'
    ) THEN
        ALTER TABLE payroll_details ADD COLUMN gross_pay numeric DEFAULT 0;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'payroll_details' AND column_name = 'net_pay'
    ) THEN
        ALTER TABLE payroll_details ADD COLUMN net_pay numeric DEFAULT 0;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'payroll_details' AND column_name = 'annual_gross_pay'
    ) THEN
        ALTER TABLE payroll_details ADD COLUMN annual_gross_pay numeric DEFAULT 0;
    END IF;
END$$;

-- SQLite: run the following statements only when connected to the sqlite file.
-- SQLite does not support IF NOT EXISTS for ALTER TABLE ADD COLUMN; instead
-- check PRAGMA table_info('payroll_details') and add columns if missing.
-- Example SQLite commands (run via sqlite3 CLI or a safe migration script):
-- PRAGMA table_info('payroll_details');
-- If 'gross_pay' missing: ALTER TABLE payroll_details ADD COLUMN gross_pay REAL DEFAULT 0;
-- If 'net_pay' missing: ALTER TABLE payroll_details ADD COLUMN net_pay REAL DEFAULT 0;
-- If 'annual_gross_pay' missing: ALTER TABLE payroll_details ADD COLUMN annual_gross_pay REAL DEFAULT 0;

-- END Migration
