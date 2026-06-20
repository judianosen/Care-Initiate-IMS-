import sys, os, traceback
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from db_postgres import get_db

# delete if exists
with get_db() as conn:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM users WHERE LOWER(username)=LOWER(%s)", ('test_recreate',))
        deleted = cur.rowcount
    conn.commit()
print('Deleted rows:', deleted)

# try recreate via admin_create_user
from main import admin_create_user
class DummyRequest:
    def __init__(self):
        self.session = {"user": {"role": "admin", "username": "tester"}}

req = DummyRequest()
try:
    resp = admin_create_user(req, username='test_recreate', password='TestPass123', role='staff', email='test_recreate@example.com')
    print('Handler returned:', type(resp), getattr(resp, 'status_code', None))
    try:
        print('Location:', resp.headers.get('location'))
    except Exception:
        pass
except Exception:
    traceback.print_exc()
