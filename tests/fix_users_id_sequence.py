import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from db_postgres import get_db

with get_db() as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT COALESCE(MAX(id), 0) as mx FROM users")
        mx = cur.fetchone()['mx']
        start = mx + 1
        cur.execute("CREATE SEQUENCE IF NOT EXISTS users_id_seq START WITH %s", (start,))
        cur.execute("ALTER SEQUENCE users_id_seq OWNED BY users.id")
        cur.execute("ALTER TABLE users ALTER COLUMN id SET DEFAULT nextval('users_id_seq')")
    conn.commit()
    print('Sequence created/attached, start=', start)
