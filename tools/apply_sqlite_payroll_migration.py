#!/usr/bin/env python3
import sqlite3
import sys
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / 'database.db'

def column_exists(conn, table, column):
    cur = conn.execute("PRAGMA table_info('%s')" % table)
    cols = [r[1] for r in cur.fetchall()]
    return column in cols

def main():
    if not DB_PATH.exists():
        print('SQLite DB not found at', DB_PATH)
        sys.exit(2)
    conn = sqlite3.connect(str(DB_PATH))
    try:
        missing = []
        for col, typ, default in [
            ('gross_pay', 'REAL', '0'),
            ('net_pay', 'REAL', '0'),
            ('annual_gross_pay', 'REAL', '0'),
        ]:
            if not column_exists(conn, 'payroll_details', col):
                print('Adding column', col)
                conn.execute(f"ALTER TABLE payroll_details ADD COLUMN {col} {typ} DEFAULT {default}")
                missing.append(col)
            else:
                print('Column exists:', col)
        if missing:
            conn.commit()
            print('Migration applied for:', missing)
        else:
            print('No changes needed')
    finally:
        conn.close()

if __name__ == '__main__':
    main()
