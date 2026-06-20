from db_postgres import PGConnectionWrapper, DIRECT_URL

with PGConnectionWrapper(DIRECT_URL) as conn:
    cur = conn.cursor()
    cur.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'payroll_details'")
    rows = cur.fetchall()
    print('payroll_details columns:')
    for r in rows:
        print(r)
