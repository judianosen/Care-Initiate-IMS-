import sqlite3

conn = sqlite3.connect('ngo.db')
c = conn.cursor()

# Check entries
c.execute('SELECT id, employee_id, work_date, hours_worked, project, task_description, status FROM timesheets WHERE employee_id = "CR-005" AND work_date = "2026-05-12"')
results = c.fetchall()
print(f'Entries for CR-005 on 2026-05-12: {len(results)}')
for row in results:
    print(row)

conn.close()