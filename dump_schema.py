import sqlite3

conn = sqlite3.connect("ngo.db")
cur = conn.cursor()

tables = [
    "users",
    "employees",
    "transactions",
    "vendors",
    "subaccounts",
    "budgets",
    "rfqs",
    "purchase_orders"
]

for table in tables:
    print(f"\n--- {table.upper()} ---")
    cur.execute(f"PRAGMA table_info({table})")
    for row in cur.fetchall():
        print(row)

conn.close()