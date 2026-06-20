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

r = client.post('/procurement/requests/add', data=req_data)
print('create', r.status_code, r.headers.get('location'))
conn = sqlite3.connect(main.DB_FILE)
conn.row_factory = sqlite3.Row
last = conn.execute('SELECT id,status FROM procurement_requests ORDER BY id DESC LIMIT 1').fetchone()
print('last', dict(last))
request_id = last['id']
r2 = client.post(f'/procurement/requests/{request_id}/submit')
print('submit', r2.status_code, r2.headers.get('location'))
status = conn.execute('SELECT status FROM procurement_requests WHERE id=?', (request_id,)).fetchone()['status']
print('status after submit', status)
r3 = client.post(f'/procurement/requests/{request_id}/approve')
print('approve', r3.status_code, r3.headers.get('location'))
status2 = conn.execute('SELECT status FROM procurement_requests WHERE id=?', (request_id,)).fetchone()['status']
print('status after approve', status2)
conn.close()
