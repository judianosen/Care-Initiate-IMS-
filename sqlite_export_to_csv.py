import sqlite3
import csv
import os

# Path to your SQLite DB
SQLITE_DB = os.getenv('SQLITE_DB', 'ngo.db')
EXPORT_DIR = os.getenv('EXPORT_DIR', 'sqlite_exports')

TABLES = [
    'users',
    'employees',
    'transactions',
    'vendors',
    'chart_of_accounts',
    'subaccounts',
    'budgets',
    'rfqs',
    'procurement_requests',
    'purchase_orders',
    'invoices',
    'payments',
]

def export_table_to_csv(conn, table):
    cursor = conn.execute(f'SELECT * FROM {table}')
    rows = cursor.fetchall()
    if not rows:
        print(f"No data in {table}")
        return
    os.makedirs(EXPORT_DIR, exist_ok=True)
    csv_path = os.path.join(EXPORT_DIR, f'{table}.csv')
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow([desc[0] for desc in cursor.description])
        writer.writerows(rows)
    print(f"Exported {table} to {csv_path}")

def main():
    conn = sqlite3.connect(SQLITE_DB)
    for table in TABLES:
        try:
            export_table_to_csv(conn, table)
        except Exception as e:
            print(f"Error exporting {table}: {e}")
    conn.close()

if __name__ == '__main__':
    main()
