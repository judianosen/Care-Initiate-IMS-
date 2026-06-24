import main
import traceback

try:
    rid = main.create_sample_payroll_run()
    print('CREATE_SAMPLE_RUN_ID:', rid)
except Exception:
    traceback.print_exc()
