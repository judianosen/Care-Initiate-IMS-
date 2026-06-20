import sys
import os
import traceback

# Ensure project root is on sys.path when running from tests/ directory
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import admin_create_user

class DummyRequest:
    def __init__(self):
        self.session = {"user": {"role": "admin", "username": "tester"}}

req = DummyRequest()

try:
    resp = admin_create_user(req, username="test_recreate", password="TestPass123", role="staff", email="test_recreate@example.com")
    print("Returned:", type(resp), getattr(resp, 'status_code', None))
    try:
        # Print redirect URL if available
        print("Location:", resp.headers.get('location'))
    except Exception:
        pass
except Exception as e:
    traceback.print_exc()
