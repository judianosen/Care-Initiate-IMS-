import importlib, json, sys, os

# Ensure project root on path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

def main(run_id=7):
    try:
        # Ensure DIRECT_URL present for local runs (override if missing)
        if not os.getenv('DIRECT_URL'):
            os.environ['DIRECT_URL'] = 'postgresql://postgres.qlwpckqzsispkjmcjzyj:MyUBfsqV90mCSaSb@aws-0-eu-west-1.pooler.supabase.com:6543/postgres?sslmode=require'
            os.environ['DATABASE_URL'] = os.environ['DIRECT_URL']
        # Use direct DB access to avoid join type-mismatch in helper functions
        import db_postgres
        with db_postgres.get_db() as conn:
            run = conn.execute('SELECT * FROM payroll_runs WHERE id = %s', (run_id,)).fetchone()
            rows = conn.execute('SELECT * FROM payroll_details WHERE payroll_run_id = %s ORDER BY id', (run_id,)).fetchall()

        print('RUN_JSON:')
        print(json.dumps(dict(run) if run else {}, default=str, indent=2))
        print('\nDETAILS_COUNT:', len(rows))
        for d in rows:
            dd = dict(d)
            emp = dd.get('employee_id') or dd.get('employee_code') or dd.get('employee_name')
            print('-', emp, '| net_pay=', dd.get('net_pay') or dd.get('net_salary'), '| basic=', dd.get('basic_salary') or dd.get('basic'))
    except Exception:
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=int, default=7)
    args = parser.parse_args()
    main(args.run)
