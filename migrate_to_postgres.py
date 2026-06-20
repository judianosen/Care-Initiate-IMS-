#!/usr/bin/env python3
"""
Database Migration Script: SQLite to PostgreSQL

This script migrates all data from the existing SQLite database to PostgreSQL.
Run this after setting up PostgreSQL and updating the .env file.

Usage:
1. Set up PostgreSQL database
2. Update .env file with PostgreSQL credentials
3. Run: python migrate_to_postgres.py
"""

import os
import sys
from pathlib import Path
import sqlite3
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Database configurations
SQLITE_DB = Path(__file__).resolve().parent / "ngo.db"

# PostgreSQL configuration
PG_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'port': int(os.getenv('DB_PORT', '5432')),
    'database': os.getenv('DB_NAME', 'ngo_accounting'),
    'user': os.getenv('DB_USER', 'postgres'),
    'password': os.getenv('DB_PASSWORD', '')
}
DATABASE_URL = os.getenv('DATABASE_URL')


def get_sqlite_connection():
    """Get SQLite connection"""
    conn = sqlite3.connect(str(SQLITE_DB))
    conn.row_factory = sqlite3.Row
    return conn

def get_postgres_connection():
    """Get PostgreSQL connection"""
    if DATABASE_URL:
        sslmode = os.getenv('DB_SSLMODE')
        if sslmode:
            return psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor, sslmode=sslmode)
        return psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)

    return psycopg2.connect(
        cursor_factory=psycopg2.extras.RealDictCursor,
        **PG_CONFIG
    )


def migrate_table(sqlite_conn, pg_conn, table_name, column_mapping=None):
    """Migrate a single table from SQLite to PostgreSQL"""
    print(f"Migrating table: {table_name}")

    # Get data from SQLite
    sqlite_cursor = sqlite_conn.cursor()
    sqlite_cursor.execute(f"SELECT * FROM {table_name}")
    rows = sqlite_cursor.fetchall()

    if not rows:
        print(f"  No data in {table_name}")
        return

    # Get column names
    columns = [desc[0] for desc in sqlite_cursor.description]

    # Apply column mapping if provided
    if column_mapping:
        columns = [column_mapping.get(col, col) for col in columns]

    # Prepare INSERT statement
    placeholders = ', '.join(['%s'] * len(columns))
    columns_str = ', '.join(columns)
    insert_sql = f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders})"
    if 'id' in columns:
        insert_sql += " ON CONFLICT (id) DO NOTHING"
    elif table_name == 'schema_version':
        insert_sql += " ON CONFLICT (version) DO NOTHING"

    # Convert data and insert
    data_to_insert = []
    for row in rows:
        row_data = []
        for col in columns:
            # Handle column name mapping
            original_col = col
            if column_mapping:
                # Find original column name
                for orig, mapped in column_mapping.items():
                    if mapped == col:
                        original_col = orig
                        break

            value = row[original_col]

            if col in ['is_active', 'wht_applied', 'is_taxable', 'is_percentage']:
                value = bool(value) if value is not None else False
            elif table_name in ['transactions', 'budgets', 'expenses', 'procurement_requests', 'procurement_items', 'purchase_orders', 'purchase_order_items', 'tax_rates', 'employee_salary_structure', 'salary_components'] and col in ['amount', 'total', 'budget', 'quantity', 'unit_cost', 'total_cost', 'total_estimated', 'total_amount', 'wht_rate', 'wht_amount', 'net_amount', 'progress', 'amountSpent', 'percentage_value', 'fixed_amount', 'gross_salary', 'allowances', 'deductions', 'taxes', 'net_pay', 'total_allowances', 'total_deductions', 'income_tax', 'pension', 'nhf', 'nhis', 'paye', 'other_deductions', 'net_salary', 'amount', 'min_income', 'max_income', 'tax_rate']:
                value = float(value) if value is not None else 0.0
            elif col in ['created_at', 'updated_at', 'updatedAt', 'date', 'start_date', 'end_date', 'delivery_date', 'generated_at', 'pay_date', 'last_password_change', 'reset_token_expiry', 'locked_until']:
                pass

            row_data.append(value)
        data_to_insert.append(row_data)

    try:
        with pg_conn.cursor() as pg_cursor:
            pg_cursor.executemany(insert_sql, data_to_insert)
        pg_conn.commit()
        print(f"  Migrated {len(data_to_insert)} rows to {table_name}")
    except Exception:
        pg_conn.rollback()
        raise

def main():
    """Main migration function"""
    print("Starting database migration from SQLite to PostgreSQL")
    print("=" * 60)

    # Check if SQLite database exists
    if not SQLITE_DB.exists():
        print(f"ERROR: SQLite database not found at {SQLITE_DB}")
        return 1

    # Test connections
    try:
        print("Testing connections...")
        sqlite_conn = get_sqlite_connection()
        print("✓ SQLite connection successful")

        pg_conn = get_postgres_connection()
        print("✓ PostgreSQL connection successful")

    except Exception as e:
        print(f"ERROR: Connection failed: {e}")
        return 1

    try:
        # Get list of tables from SQLite
        sqlite_cursor = sqlite_conn.cursor()
        sqlite_cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        tables = [row[0] for row in sqlite_cursor.fetchall()]

        ordered_tables = [
            'users', 'donors', 'projects', 'chart_of_accounts', 'subaccounts', 'budgets',
            'vendors', 'reports', 'schema_version', 'db_health_log', 'audit_log', 'tax_rates',
            'salary_components', 'employees', 'payroll_runs', 'expenses', 'payroll_deductions',
            'employee_salary_structure', 'payroll_details', 'payslips',
            'procurement_requests', 'procurement_items', 'purchase_orders', 'purchase_order_items',
            'transactions'
        ]

        tables = [t for t in ordered_tables if t in tables] + [t for t in tables if t not in ordered_tables]

        print(f"Found tables: {', '.join(tables)}")

        # Define column mappings for any schema differences
        column_mappings = {
            # Add mappings if column names differ between SQLite and PostgreSQL
        }

        # Migrate each table
        for table in tables:
            try:
                migrate_table(sqlite_conn, pg_conn, table, column_mappings.get(table))
            except Exception as e:
                print(f"ERROR migrating {table}: {e}")
                # Continue with other tables

        print("=" * 60)
        print("Migration completed!")
        print("\nNext steps:")
        print("1. Update your .env file: set USE_SQLITE=false")
        print("2. Restart the application")
        print("3. Test that everything works with PostgreSQL")
        print("4. Optionally backup and remove the SQLite file")

    except Exception as e:
        print(f"ERROR during migration: {e}")
        return 1

    finally:
        sqlite_conn.close()
        pg_conn.close()

    return 0

if __name__ == "__main__":
    sys.exit(main())