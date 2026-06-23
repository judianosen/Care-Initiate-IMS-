import os, sys
# Set the project root on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Provide DIRECT_URL and DATABASE_URL if not present (adjust as needed)
if not os.getenv('DIRECT_URL'):
    os.environ['DIRECT_URL'] = 'postgresql://postgres.qlwpckqzsispkjmcjzyj:MyUBfsqV90mCSaSb@aws-0-eu-west-1.pooler.supabase.com:6543/postgres?sslmode=require'
    os.environ['DATABASE_URL'] = os.environ['DIRECT_URL']

print('Using DIRECT_URL from environment')

try:
    import db_postgres
    print('Imported db_postgres')
    with db_postgres.get_db() as conn:
        cur = conn.cursor()
        try:
            cur.execute('SELECT 1')
            row = cur.fetchone()
            print('SELECT 1 ->', row)
        except Exception as e:
            print('Query failed:', e)
except Exception as e:
    import traceback
    print('Import or connection failed:')
    traceback.print_exc()
