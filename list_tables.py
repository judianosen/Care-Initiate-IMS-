import os
import psycopg2
from psycopg2.extras import RealDictCursor

url = os.getenv('DIRECT_URL') or 'postgresql://postgres.qlwpckqzsispkjmcjzyj:TempPass2026ABC@aws-0-eu-west-1.pooler.supabase.com:5432/postgres'
conn = psycopg2.connect(url)
cur = conn.cursor(cursor_factory=RealDictCursor)

# Get all tables in the current schema
cur.execute("""
SELECT table_name FROM information_schema.tables 
WHERE table_schema = current_schema() 
ORDER BY table_name
""")

tables = [r['table_name'] for r in cur.fetchall()]
print("Tables in database:")
for t in sorted(tables):
    print(f"  {t}")

conn.close()
