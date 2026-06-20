import sqlite3
import os

path = os.path.join(os.getcwd(), 'database.db')
print('path=', path)
conn = sqlite3.connect(path)
conn.row_factory = sqlite3.Row
cur = conn.cursor()
cur.execute('SELECT id, username, password, role, is_active FROM users ORDER BY id')
rows = cur.fetchall()
for row in rows:
    print(dict(row))
conn.close()
