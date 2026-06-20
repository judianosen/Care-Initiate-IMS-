import sqlite3
import os

print('NGO DB exists:', os.path.exists('ngo.db'))
if not os.path.exists('ngo.db'):
    raise SystemExit(1)

conn = sqlite3.connect('ngo.db')
cur = conn.cursor()
try:
    cur.execute('SELECT id, username, password, role, is_active FROM users')
    rows = cur.fetchall()
    print('users count', len(rows))
    for row in rows:
        print(row)
except Exception as e:
    print('error reading users table', e)
finally:
    conn.close()
