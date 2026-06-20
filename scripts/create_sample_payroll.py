import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from main import build_payroll_detail_record, create_payroll_run_from_records

# Create a fake employee dict matching expected fields
employee = {
    'employee_id': 'EMP1001',
    'first_name': 'Alice',
    'last_name': 'Smith',
    'basic_salary': 150000.0,
    'level': 'Staff',
    'actual_start_date_of_contract': None,
    'actual_end_date_of_contract': None,
}

# row can be empty to use employee defaults
row = {}

record = build_payroll_detail_record(employee, row)
print('Built payroll record:', record)

payroll_period = '2026-06'
pay_date = '2026-06-30'
processed_by = 'script'

run_id = create_payroll_run_from_records(payroll_period, pay_date, [record], processed_by)
print('Created payroll run id:', run_id)
