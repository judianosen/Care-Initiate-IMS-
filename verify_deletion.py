import sqlite3

conn = sqlite3.connect('C:/Users/Administrator/Desktop/ngo_accounting_v7/ngo.db')
conn.row_factory = sqlite3.Row
cur = conn.cursor()

print('REMAINING EMPLOYEES:')
for row in cur.execute('SELECT id, employee_id, full_name, is_active FROM employees ORDER BY id').fetchall():
    print(dict(row))

print('\nUSERS WITH NULL OR DELETED EMPLOYEE_ID:')
for row in cur.execute('SELECT id, employee_id, username, email, role, is_active FROM users WHERE employee_id IS NULL').fetchall():
    print(dict(row))

conn.close()