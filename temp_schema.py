from db_postgres import get_db

with get_db() as conn:
    cur = conn.cursor()
    cur.execute("SELECT column_name, ordinal_position, data_type, is_nullable FROM information_schema.columns WHERE table_name = %s ORDER BY ordinal_position", ("transactions",))
    for row in cur.fetchall():
        print(row)
