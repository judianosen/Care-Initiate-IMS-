import sqlite3

conn = sqlite3.connect('ngo.db')
conn.row_factory = sqlite3.Row
c = conn.cursor()
c.execute('SELECT * FROM employees WHERE is_active = 1 ORDER BY created_at DESC')
employees = c.fetchall()
print(f'Found {len(employees)} active employees')
for emp in employees:
    print(f'  {emp["employee_id"]}: {emp["first_name"]} {emp["last_name"]}')
conn.close()