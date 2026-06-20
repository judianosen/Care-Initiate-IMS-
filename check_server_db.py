import sqlite3

conn = sqlite3.connect('C:/Users/Administrator/ngo.db')
conn.row_factory = sqlite3.Row
c = conn.cursor()
c.execute('SELECT employee_id, first_name, last_name, is_active FROM employees')
rows = c.fetchall()
print(f'Found {len(rows)} total employees in C:/Users/Administrator/ngo.db')
for row in rows:
    print(f'  {row["employee_id"]}: {row["first_name"]} {row["last_name"]} (active: {row["is_active"]})')
c.execute('SELECT employee_id, first_name, last_name, is_active FROM employees WHERE is_active = 1')
active_rows = c.fetchall()
print(f'Found {len(active_rows)} active employees')
conn.close()