import sqlite3
import json
import os

db = os.path.join(os.path.dirname(__file__), '..', 'database.db')
print('DB path:', db)
print('DB exists:', os.path.exists(db))
conn = sqlite3.connect(db)
conn.row_factory = sqlite3.Row
cur = conn.cursor()
cur.execute('SELECT id,title,status,requested_by FROM procurement_requests ORDER BY id DESC LIMIT 10')
rows = cur.fetchall()
print(json.dumps([dict(r) for r in rows], indent=2, default=str))
