from fastapi.testclient import TestClient
import main

client = TestClient(main.app)
response = client.get('/add-employee')
print('status', response.status_code)
print(response.text[:2000])
