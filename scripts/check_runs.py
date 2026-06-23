import importlib, traceback, os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

try:
    m = importlib.import_module('main')
    print('Imported main')
    if hasattr(m, 'get_payroll_runs'):
        runs = m.get_payroll_runs()
        print('Payroll runs:')
        print('TYPE:', type(runs))
        try:
            print('LEN:', len(runs))
        except Exception:
            print('LEN: (no len)')
        try:
            for r in runs:
                print(repr(r))
        except Exception:
            print('ITERATION FAILED, repr(runs)=', repr(runs))
        if runs:
            # pick most recent run id
            try:
                last = runs[0]
                run_id = last.get('id') if isinstance(last, dict) else last[0]
                print('\nUsing run_id =', run_id)
                if hasattr(m, 'get_payroll_details_with_employee_info'):
                    details = m.get_payroll_details_with_employee_info(run_id)
                    print('Details count:', len(details))
                    for d in details[:5]:
                        print(d)
            except Exception:
                traceback.print_exc()
    else:
        print('get_payroll_runs not available')
except Exception:
    traceback.print_exc()
