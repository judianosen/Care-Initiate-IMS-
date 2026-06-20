from fastapi.testclient import TestClient
import main
import traceback

client = TestClient(main.app)
try:
    r = client.post('/procurement/requests/4/approve', data={'approver_role':'Supervisor','comments':'ok'})
    print('STATUS', r.status_code)
    print('HEADERS', r.headers)
    print('TEXT', r.text[:2000])
except Exception:
    traceback.print_exc()
