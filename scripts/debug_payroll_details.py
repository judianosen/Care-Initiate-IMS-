import importlib, sys, os, traceback

# Ensure workspace root on path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
main = importlib.import_module('main')

if __name__ == '__main__':
    try:
        print('Running debug_payroll_details...')
        main.debug_payroll_details_schema()
    except Exception:
        traceback.print_exc()
