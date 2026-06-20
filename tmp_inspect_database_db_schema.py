import sqlite3
import os
path = os.path.join(os.getcwd(), 'database.db')
print('path=', path)
conn = sqlite3.connect(path)
cur = conn.cursor()
cur.execute('PRAGMA table_info(users)')
for row in cur.fetchall():
    print(row)
conn.close()
