import os
import psycopg2
from psycopg2.extras import RealDictCursor

url = os.getenv('DIRECT_URL') or 'postgresql://postgres.qlwpckqzsispkjmcjzyj:TempPass2026ABC@aws-0-eu-west-1.pooler.supabase.com:5432/postgres'
print(f"Connecting to: {url}")
conn = psycopg2.connect(url)
cur = conn.cursor(cursor_factory=RealDictCursor)

cur.execute("SELECT id, username, role FROM users WHERE lower(coalesce(role, '')) IN ('finance','finance manager') ORDER BY id")
rows = cur.fetchall()
print(f"Found {len(rows)} user(s) with finance role")
for r in rows:
    print(f"  - {r['id']} | {r['username']} | {r['role']}")

if rows:
    try:
        cur.execute("UPDATE users SET role = %s WHERE lower(coalesce(role, '')) IN ('finance','finance manager')", ('other',))
        conn.commit()
        print(f"Updated {cur.rowcount} row(s) to role='other'.")
    except Exception as e:
        print('Error updating users:', e)
        conn.rollback()

# Verify none remain
cur.execute("SELECT count(*) AS cnt FROM users WHERE lower(coalesce(role, '')) IN ('finance','finance manager')")
remaining = cur.fetchone()['cnt']
print(f"Remaining finance-role users: {remaining}")

conn.close()
