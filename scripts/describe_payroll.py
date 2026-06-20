import sqlite3
conn = sqlite3.connect('database.db')
conn.row_factory = sqlite3.Row
print('payroll_details schema:')
for r in conn.execute("PRAGMA table_info(payroll_details)").fetchall():
    print(dict(r))

print('\nsample columns in payroll_runs:')
for r in conn.execute("PRAGMA table_info(payroll_runs)").fetchall():
    print(dict(r))
conn.close()
