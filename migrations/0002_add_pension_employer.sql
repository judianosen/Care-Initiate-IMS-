-- Migration: add pension_employer column to payroll_details
-- Postgres-friendly
ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS pension_employer numeric DEFAULT 0;

-- SQLite fallback (may fail if column exists)
-- Note: SQLite ALTER TABLE only supports ADD COLUMN; this will be ignored if column already exists.
-- Use the accompanying Python migration script for robust application.
-- ALTER TABLE payroll_details ADD COLUMN pension_employer REAL DEFAULT 0;
