#!/usr/bin/env python3
import traceback

try:
    import main
    print('Imported main')
    rid = main.create_sample_payroll_run()
    print('Created payroll run id:', rid)
except Exception:
    traceback.print_exc()
    raise
