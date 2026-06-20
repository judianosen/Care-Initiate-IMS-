import sqlite3, json
import main

conn = sqlite3.connect(main.DB_FILE)
conn.row_factory = sqlite3.Row
rows = conn.execute('SELECT id,status FROM procurement_requests ORDER BY id DESC LIMIT 10').fetchall()
conn.close()
with open('tmp_proc_db_status.json', 'w') as f:
    json.dump([{'id': row['id'], 'status': row['status']} for row in rows], f)
