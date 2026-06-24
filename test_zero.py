from main import zero_fields_for_zero_days

samples = [
    {'employee_id': 'E1', 'days': 0, 'gross_salary': 1000.0, 'total_allowances': 200.0, 'net_salary': 800.0, 'total_deductions': 400.0},
    {'employee_id': 'E2', 'days': 5, 'gross_salary': 1200.0, 'total_allowances': 100.0, 'net_salary': 1100.0, 'total_deductions': 100.0},
    {'employee_id': 'E3', 'timesheet_days': '0', 'gross_pay': 900.0, 'allowances_total': 50.0, 'net_pay': 850.0},
    {'employee_id': 'E4', 'worked_days': None, 'gross_salary': 700.0, 'net_salary': 700.0},
]

for i, rec in enumerate(samples, 1):
    print(f"--- Sample {i} before:")
    print(rec)
    zero_fields_for_zero_days(rec)
    print(f"--- Sample {i} after:")
    print(rec)
    print()
