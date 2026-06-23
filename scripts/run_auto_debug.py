import sys, os
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, project_root)

if not os.getenv('DIRECT_URL'):
    os.environ['DIRECT_URL'] = os.environ.get('DATABASE_URL','')

import main

print('Calling process_payroll_run_automated...')
try:
    rid = main.process_payroll_run_automated('2026-06', '2026-06-21', [12,15,14,13], processed_by='tester')
    print('Returned payroll_run_id:', rid)
except Exception as e:
    import traceback
    traceback.print_exc()
    print('Error during automated run:', e)
