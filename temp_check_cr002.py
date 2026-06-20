import sqlite3
import os
path = os.path.join(os.getcwd(), 'ngo.db')
print('DB', path)
conn = sqlite3.connect(path)
conn.row_factory = sqlite3.Row
cur = conn.cursor()
print('columns', [r[1] for r in cur.execute('PRAGMA table_info(employees)')])
print('count CR-002', cur.execute('SELECT COUNT(*) c FROM employees WHERE LOWER(employee_id)=LOWER(?)', ('CR-002',)).fetchone()['c'])
rows = cur.execute('SELECT id, employee_id, first_name, last_name, is_active FROM employees WHERE employee_id LIKE ? COLLATE NOCASE', ('%CR-002%',)).fetchall()
print('rows', [dict(r) for r in rows])
conn.close()
