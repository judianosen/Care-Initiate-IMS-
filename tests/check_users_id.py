import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from db_postgres import get_db

with get_db() as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT column_name, column_default, is_nullable, data_type FROM information_schema.columns WHERE table_name = 'users' AND table_schema = current_schema() ORDER BY ordinal_position")
        rows = cur.fetchall()
        for r in rows:
            print(r)

    with conn.cursor() as cur:
        cur.execute("SELECT pg_get_serial_sequence('users','id')")
        print('serial_sequence:', cur.fetchone())
