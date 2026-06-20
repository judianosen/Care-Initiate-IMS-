from fastapi.testclient import TestClient
import sys
sys.path.insert(0, r'C:/Users/Administrator/Desktop/ngo_accounting_v7')
import main
client = TestClient(main.app)
resp = client.get('/portal/timesheet')
print('STATUS', resp.status_code)
print(resp.text[:2000])
