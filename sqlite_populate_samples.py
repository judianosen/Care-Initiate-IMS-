import sqlite3
import os
from datetime import datetime

DB = os.getenv('SQLITE_DB', 'ngo.db')

SAMPLE_VALUES = {
    'date': lambda: datetime.now().strftime('%Y-%m-%d'),
    'created_at': lambda: datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    'updated_at': lambda: datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    'email': lambda: 'sample@example.com',
    'name': lambda: 'Sample',
    'username': lambda: 'sampleuser',
    'password': lambda: 'password',
    'employee_id': lambda: 'EMP-001',
    'amount': lambda: 0,
    'total_amount': lambda: 0,
    'is_active': lambda: 1,
    'phone': lambda: '0000000000',
}

TARGET_TABLES = [
    'users',
    'employees',
    'transactions',
    'vendors',
    'subaccounts',
    'budgets',
    'rfqs',
    'procurement_requests',
    'purchase_orders',
    'invoices',
    'payments',
]


def sample_for_column(col):
    key = col.lower()
    for k, fn in SAMPLE_VALUES.items():
        if k in key:
            return fn()
    # default sample
    return None


def seed_table(conn, table):
    cur = conn.cursor()
    # check count
    try:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        cnt = cur.fetchone()[0]
    except Exception as e:
        print(f"Skipping {table}: cannot query table ({e})")
        return
    if cnt > 0:
        print(f"{table}: already has {cnt} rows, skipping.")
        return

    # get columns
    try:
        cur.execute(f"PRAGMA table_info({table})")
        cols_info = cur.fetchall()
    except Exception as e:
        print(f"Failed to get schema for {table}: {e}")
        return

    if not cols_info:
        print(f"No schema found for {table}, skipping.")
        return

    cols = [c[1] for c in cols_info]
    # exclude autoincrement primary key if present
    insert_cols = [c for c in cols if c.lower() not in ('id',)]

    values = []
    for c in insert_cols:
        v = sample_for_column(c)
        values.append(v)

    placeholders = ','.join(['?'] * len(insert_cols))
    sql = f"INSERT OR IGNORE INTO {table} ({', '.join(insert_cols)}) VALUES ({placeholders})"
    try:
        cur.execute(sql, values)
        conn.commit()
        print(f"Inserted sample into {table}: {values}")
    except Exception as e:
        print(f"Failed inserting into {table}: {e}")


def main():
    if not os.path.exists(DB):
        print(f"SQLite DB not found at {DB}")
        return
    conn = sqlite3.connect(DB)
    for t in TARGET_TABLES:
        seed_table(conn, t)
    conn.close()


if __name__ == '__main__':
    main()
