import sys
import os
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import app


def main():
    client = TestClient(app)

    ADMIN_USERNAME = os.getenv('ADMIN_USERNAME', 'admin')
    ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', 'admin')

    print('Starting in-process test client...')

    # First ensure /status
    resp = client.get('/status')
    print('status:', resp.status_code, resp.text[:200])

    # Login as admin
    print('\nLogging in as admin...')
    resp = client.post('/login', data={'username': 'admin', 'password': 'admin'})
    print('login status', resp.status_code)
    print('login headers', resp.headers.get('location'))
    print('login body:', resp.text[:400])

    # Create user if login succeeded
    if resp.status_code in (200, 303):
        resp2 = client.post('/admin/create-user', data={'username': 'test_flow_user', 'password': 'PassTest123', 'role': 'staff', 'email': 'test_flow@example.com'})
        print('create status', resp2.status_code, resp2.headers.get('location'))
        resp3 = client.post('/admin/delete-user', data={'username': 'test_flow_user'})
        print('delete status', resp3.status_code, resp3.headers.get('location'))
        resp4 = client.post('/admin/create-user', data={'username': 'test_flow_user', 'password': 'PassTest123', 'role': 'staff', 'email': 'test_flow@example.com'})
        print('recreate status', resp4.status_code, resp4.headers.get('location'))
        print('recreate body:', resp4.text[:400])
    else:
        print('login failed; cannot proceed')


if __name__ == '__main__':
    main()
