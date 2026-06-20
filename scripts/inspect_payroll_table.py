import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from db_postgres import PGConnectionWrapper

# Use DIRECT_URL from db_postgres if available
from db_postgres import DIRECT_URL

with PGConnectionWrapper(DIRECT_URL) as conn:
    cur = conn.cursor()
    cur.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'payroll_runs'")
    rows = cur.fetchall()
    print('payroll_runs columns:')
    for r in rows:
        print(r)
