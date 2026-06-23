import importlib, traceback, os, sys, urllib.request
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
out_dir = os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')), 'scripts')
try:
    m = importlib.import_module('main')
    print('Imported main')
except Exception:
    print('Failed to import main')
    traceback.print_exc()
    m = None

# Try to create sample payroll run by calling helper directly
created_run = None
if m:
    for name in ('finance_schedules_debug_populate','create_sample_payroll_run'):
        if hasattr(m, name):
            try:
                print(f'Calling {name}()')
                res = getattr(m, name)()
                print('Returned:', repr(res))
                # if JSONResponse-like, try to get run_id
                try:
                    rid = None
                    if hasattr(res, 'body') and res.body:
                        import json
                        j = json.loads(res.body)
                        rid = j.get('run_id') or j.get('id') or j.get('created_run')
                    elif isinstance(res, (dict,)):
                        rid = res.get('run_id') or res.get('id')
                    elif isinstance(res, (int,)):
                        rid = res
                    if rid:
                        created_run = rid
                except Exception:
                    pass
            except Exception:
                print(f'{name}() raised:')
                traceback.print_exc()

# If no run id found via helpers, try to inspect DB via get_payroll_runs
if not created_run and m and hasattr(m, 'get_payroll_runs'):
    try:
        runs = m.get_payroll_runs()
        if runs:
            last = runs[0]
            run_id = last.get('id') if isinstance(last, dict) else (last[0] if hasattr(last, '__len__') else None)
            created_run = run_id
            print('Derived run_id from get_payroll_runs():', created_run)
        else:
            print('No payroll runs found via get_payroll_runs()')
    except Exception:
        traceback.print_exc()

print('Using run_id =', created_run)

# Fetch pages from running server
base = 'http://127.0.0.1:8001'
pages = [('/payment-schedules','payment_schedules_http.html')]
if created_run:
    pages.append((f'/payment-schedules/paye?run_id={created_run}','payment_schedules_paye.html'))

for path, fname in pages:
    url = base + path
    try:
        print('Fetching', url)
        resp = urllib.request.urlopen(url, timeout=5)
        data = resp.read().decode('utf-8', errors='replace')
        with open(os.path.join(out_dir, fname), 'w', encoding='utf-8') as f:
            f.write(data)
        print('Saved', fname, '(%d bytes)' % len(data))
    except Exception as e:
        print('Fetch failed for', url, ':', e)

print('Smoke test complete')
