from fastapi.testclient import TestClient
import main

client = TestClient(main.app)
resp = client.get('/add-employee')
print('status', resp.status_code)
print(resp.headers)
print(resp.text[:4000])
