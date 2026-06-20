import sys
import os
import traceback
# ensure project root on path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from db_postgres import get_db

try:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM users WHERE LOWER(username)=LOWER(%s)", ('test_recreate',))
            print('exists?', bool(cur.fetchone()))
            cur.execute(
                "INSERT INTO users (username, password, email, role, is_active) VALUES (%s,%s,%s,%s,%s)",
                ('test_recreate', 'hashme', 'test_recreate@example.com', 'staff', 1)
            )
        conn.commit()
    print('Insert succeeded')
except Exception:
    traceback.print_exc()
