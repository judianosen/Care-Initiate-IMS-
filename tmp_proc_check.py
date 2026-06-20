from fastapi.testclient import TestClient
import main, sqlite3

client = TestClient(main.app)
req_data = {
    'title': 'Test Approval',
    'department': 'Ops',
    'project': 'TEST',
    'requested_by': 'Admin',
    'notes': 'Test',
    'procurement_method': 'RFQ'
}
req_data['item_description[1]'] = 'Item 1'
req_data['item_quantity[1]'] = '1'
req_data['item_unit_cost[1]'] = '100'

with open('tmp_proc_check_out.txt', 'w') as out:
    r = client.post('/procurement/requests/add', data=req_data)
    out.write(f'create {r.status_code} {r.headers.get("location")}\n')
    conn = sqlite3.connect(main.DB_FILE)
    conn.row_factory = sqlite3.Row
    last = conn.execute('SELECT id,status FROM procurement_requests ORDER BY id DESC LIMIT 1').fetchone()
    out.write(f'last {dict(last)}\n')
    request_id = last['id']
    r2 = client.post(f'/procurement/requests/{request_id}/submit')
    out.write(f'submit {r2.status_code} {r2.headers.get("location")}\n')
    status = conn.execute('SELECT status FROM procurement_requests WHERE id=?', (request_id,)).fetchone()['status']
    out.write(f'status after submit {status}\n')
    r3 = client.post(f'/procurement/requests/{request_id}/approve')
    out.write(f'approve {r3.status_code} {r3.headers.get("location")}\n')
    status2 = conn.execute('SELECT status FROM procurement_requests WHERE id=?', (request_id,)).fetchone()['status']
    out.write(f'status after approve {status2}\n')
    conn.close()
