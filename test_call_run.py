import traceback
import main

RID = 30
try:
    pr = main.get_payroll_run(RID)
    print('get_payroll_run returned:', pr)
except Exception:
    traceback.print_exc()

try:
    details = main.get_payroll_details(RID)
    print('get_payroll_details returned count:', len(details) if details is not None else None)
    for d in (details or [])[:5]:
        print(d)
except Exception:
    traceback.print_exc()
