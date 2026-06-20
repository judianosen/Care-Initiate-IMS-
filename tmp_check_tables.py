import os
import psycopg2
url = os.getenv('DIRECT_URL', 'postgresql://postgres.qlwpckqzsispkjmcjzyj:TempPass2026ABC@aws-0-eu-west-1.pooler.supabase.com:5432/postgres')
print('using', url)
conn = psycopg2.connect(url)
cur = conn.cursor()
cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema() ORDER BY table_name")
for row in cur.fetchall():
    print(row[0])
conn.close()
