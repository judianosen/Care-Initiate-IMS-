import os, sys
# ensure project root on path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

try:
    from db_postgres import get_db
except Exception:
    print('Failed to import db_postgres.get_db')
    raise

print('Using DB connection to inspect payroll_runs')
with get_db() as conn:
    try:
        cur = conn.execute('SELECT COUNT(*) AS cnt FROM payroll_runs')
        row = cur.fetchone()
        if row is None:
            print('No rows returned for COUNT')
        else:
            # adapt to RowWrapper/dict or tuple
            try:
                cnt = row.get('cnt') if hasattr(row, 'get') else (row[0] if len(row) > 0 else None)
            except Exception:
                try:
                    cnt = row[0]
                except Exception:
                    cnt = None
            print('payroll_runs COUNT =', cnt)
    except Exception as e:
        print('COUNT query failed:', e)

    try:
        rows = conn.execute('SELECT id, payroll_period, pay_date, processed_by_name, created_at FROM payroll_runs ORDER BY id DESC LIMIT 10').fetchall()
        print('Latest payroll_runs rows:')
        if not rows:
            print('(no rows)')
        for r in rows:
            # pretty print row
            try:
                print({k: (r.get(k) if hasattr(r, 'get') else r[i]) for i,k in enumerate(['id','payroll_period','pay_date','processed_by_name','created_at'])})
            except Exception:
                print(repr(r))
    except Exception as e:
        print('Select rows failed:', e)
