"""
Run this script to add the `pension_employer` column to `payroll_details`.
It will try Postgres-style ALTER first, then SQLite-style if needed.
Usage:
    python scripts/migrate_add_pension_employer.py
"""
import sys
from pathlib import Path

# Import get_db from the app if available
try:
    from main import get_db
except Exception:
    # Fallback: try to find db connection via sqlite3 directly using DB_FILE
    get_db = None

SQL_POSTGRES = "ALTER TABLE payroll_details ADD COLUMN IF NOT EXISTS pension_employer numeric DEFAULT 0;"
SQL_SQLITE = "ALTER TABLE payroll_details ADD COLUMN pension_employer REAL DEFAULT 0;"


def run_migration():
    if get_db:
        with get_db() as conn:
            try:
                # Try Postgres-style
                with conn.cursor() as cur:
                    cur.execute(SQL_POSTGRES)
                try:
                    conn.commit()
                except Exception:
                    pass
                print('Applied Postgres ALTER TABLE (or column already existed).')
                return 0
            except Exception:
                try:
                    conn.execute(SQL_SQLITE)
                    try:
                        conn.commit()
                    except Exception:
                        pass
                    print('Applied SQLite ALTER TABLE (or column already existed).')
                    return 0
                except Exception as e:
                    print('Failed to apply migration using get_db wrapper:', e)
    # Fallback: try direct sqlite3 against local DB file
    try:
        from main import DB_FILE
        import sqlite3
        db_path = str(DB_FILE)
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        try:
            cur.execute(SQL_SQLITE)
            conn.commit()
            print('Applied SQLite ALTER TABLE via sqlite3.')
            return 0
        except Exception as e:
            print('SQLite direct execution failed:', e)
        finally:
            conn.close()
    except Exception as e:
        print('Fallback sqlite migration failed:', e)

    print('Migration failed. Please apply migrations manually using the SQL in migrations/0002_add_pension_employer.sql')
    return 1


if __name__ == '__main__':
    sys.exit(run_migration())
