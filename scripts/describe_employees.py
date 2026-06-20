import sqlite3
from pprint import pprint
conn = sqlite3.connect('database.db')
conn.row_factory = sqlite3.Row
print('Tables:')
for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
    print(' -', row[0])

print('\nemployees schema:')
for r in conn.execute("PRAGMA table_info(employees)").fetchall():
    print(dict(r))

print('\nSample row count:')
try:
    print(conn.execute('SELECT COUNT(*) as c FROM employees').fetchone()['c'])
except Exception as e:
    print('ERR', e)
conn.close()
