import sqlite3
import os
import json

script_dir = os.path.dirname(__file__)
db_path = os.path.join(script_dir, '..', 'database.db')
print('DB:', db_path)
conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row
cur = conn.cursor()
cur.execute('SELECT id, title, status FROM procurement_requests ORDER BY id DESC LIMIT 1')
row = cur.fetchone()
if not row:
    print('No procurement requests found.')
    raise SystemExit(1)
req_id = row['id']
print('Using request id:', req_id, 'title:', row['title'], 'status:', row['status'])

# Check existing finance pending
cur.execute("SELECT * FROM procurement_request_approvals WHERE procurement_request_id = ? AND lower(approver_role) = 'finance manager'", (req_id,))
exists = cur.fetchone()
if exists:
    print('Finance approval already exists:', dict(exists))
else:
    print('Inserting finance approval (Pending)...')
    cur.execute("INSERT INTO procurement_request_approvals (procurement_request_id, approver_role, status, comments, created_at, updated_at) VALUES (?, ?, 'Pending', ?, datetime('now'), datetime('now'))", (req_id, 'Finance Manager', 'Saved to Procurement Approval Inbox'))
    cur.execute("UPDATE procurement_requests SET status = 'Pending Finance', updated_at = datetime('now') WHERE id = ?", (req_id,))
    conn.commit()
    print('Inserted and updated request status.')

# Print approvals for this request
cur.execute('SELECT id, approver_role, status, comments, created_at FROM procurement_request_approvals WHERE procurement_request_id = ? ORDER BY id', (req_id,))
rows = cur.fetchall()
print('Approvals:')
print(json.dumps([dict(r) for r in rows], indent=2, default=str))

# Print request row
cur.execute('SELECT id, title, status FROM procurement_requests WHERE id = ?', (req_id,))
print('Request:')
print(json.dumps(dict(cur.fetchone()), indent=2, default=str))

conn.close()
