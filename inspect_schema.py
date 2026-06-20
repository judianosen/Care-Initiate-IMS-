import sqlite3
from pathlib import Path
path = Path('ngo.db')
print('exists', path.exists(), path)
conn = sqlite3.connect(path)
c = conn.cursor()
c.execute('PRAGMA table_info(employees)')
for row in c.fetchall():
    print(row)
conn.close()
