from fastapi.testclient import TestClient
import main
client = TestClient(main.app)
print([ (r.path, list(r.methods)) for r in main.app.routes if '/admin/edit-user' in r.path])
r = client.get('/admin/edit-user')
print('GET', r.status_code)
print(r.text[:400])
