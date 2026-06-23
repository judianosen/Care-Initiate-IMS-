import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
if not os.getenv('DIRECT_URL'):
    os.environ['DIRECT_URL'] = 'postgresql://postgres.qlwpckqzsispkjmcjzyj:MyUBfsqV90mCSaSb@aws-0-eu-west-1.pooler.supabase.com:6543/postgres?sslmode=require'
    os.environ['DATABASE_URL'] = os.environ['DIRECT_URL']

import db_postgres

with db_postgres.get_db() as conn:
    with conn.cursor() as cur:
        try:
            cur.execute("SELECT column_name, data_type, is_generated FROM information_schema.columns WHERE table_name = %s ORDER BY ordinal_position", ('payroll_details',))
            cols = cur.fetchall()
            print('COLUMNS:')
            for c in cols:
                print(' ', dict(c))
        except Exception as e:
            print('information_schema query failed:', e)
        try:
            cur.execute('SELECT count(*) AS cnt FROM payroll_details')
            print('COUNT:', cur.fetchone())
        except Exception as e:
            print('count query failed:', e)
        try:
            cur.execute("SELECT * FROM payroll_details LIMIT 5")
            rows = cur.fetchall()
            print('SAMPLE ROWS:', len(rows))
            for r in rows:
                print(dict(r))
        except Exception as e:
            print('select sample failed:', e)
