import importlib, traceback, json, os, sys

# Ensure project root is on sys.path so we can import main.py from scripts/
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


def try_call():
    try:
        m = importlib.import_module('main')
    except Exception:
        print('ERROR: failed to import main')
        traceback.print_exc()
        return

    print('Imported main successfully')

    # Candidate helper names to try
    func_names = [
        'create_sample_payroll_run',
        'admin_create_sample_payroll_get',
        'admin_create_sample_payroll',
        'finance_schedules_debug_populate',
        'create_sample_payroll'
    ]

    for name in func_names:
        if hasattr(m, name):
            print(f"Found {name}() -- attempting to call without args")
            try:
                res = getattr(m, name)()
                print(f"{name}() returned: {repr(res)}")
            except TypeError as e:
                print(f"{name}() call failed with TypeError: {e}")
            except Exception:
                print(f"{name}() call raised exception:")
                traceback.print_exc()
        else:
            print(f"{name} not found")

    # Try to create a minimal payroll run using create_payroll_run_from_records
    if hasattr(m, 'create_payroll_run_from_records'):
        print('\nAttempting create_payroll_run_from_records with minimal record...')
        try:
            rec = {}
            run_id = m.create_payroll_run_from_records('2026-06', '2026-06-30', [rec], processed_by='script')
            print('create_payroll_run_from_records returned:', run_id)
            if hasattr(m, 'create_schedules_and_transactions_for_run'):
                try:
                    m.create_schedules_and_transactions_for_run(run_id)
                    print('create_schedules_and_transactions_for_run executed')
                except Exception:
                    print('create_schedules_and_transactions_for_run raised:')
                    traceback.print_exc()
        except Exception:
            print('create_payroll_run_from_records raised:')
            traceback.print_exc()
    else:
        print('\ncreate_payroll_run_from_records not available')


if __name__ == '__main__':
    try_call()
