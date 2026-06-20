import os
import psycopg2
from psycopg2.extras import RealDictCursor

url = os.getenv('DIRECT_URL') or 'postgresql://postgres.qlwpckqzsispkjmcjzyj:TempPass2026ABC@aws-0-eu-west-1.pooler.supabase.com:5432/postgres'
conn = psycopg2.connect(url)
cur = conn.cursor(cursor_factory=RealDictCursor)
cur.execute("SELECT column_name, data_type, is_nullable FROM information_schema.columns WHERE table_name='users' ORDER BY ordinal_position")
print('USER COLUMNS:')
for r in cur.fetchall():
    print(r)
cur.execute("SELECT count(*) FROM users")
print('USER COUNT:', cur.fetchone()['count'])
cur.execute("SELECT id, username, role, email, employee_id, is_active FROM users ORDER BY id LIMIT 10")
print('SAMPLE USERS:')
for r in cur.fetchall():
    print(r)
cur.execute("SELECT count(*) FROM employees")
print('EMP COUNT:', cur.fetchone()['count'])
cur.execute("SELECT id, employee_id, name, email FROM employees ORDER BY id LIMIT 10")
print('SAMPLE EMPLOYEES:')
for r in cur.fetchall():
    print(r)
conn.close()
