#!/usr/bin/env python3
import sqlite3
from datetime import datetime

DB = 'ngo.db'
EMPLOYEE_ID = 'CR-0002'
WORK_DATE = '2026-05-10'
MONTH = 5
YEAR = 2026

print('Connecting to', DB)
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
c = conn.cursor()

# Insert a timesheet record for a payroll employee if it doesn't already exist
existing = c.execute('SELECT id, status FROM timesheets WHERE employee_id = ? AND work_date = ?', (EMPLOYEE_ID, WORK_DATE)).fetchone()
if existing:
    print('Timesheet already exists:', dict(existing))
else:
    c.execute(
        'INSERT INTO timesheets (employee_id, work_date, hours_worked, is_present, project, task_description, status, approved_by, approved_at, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime(\'now\'), datetime(\'now\'))',
        (EMPLOYEE_ID, WORK_DATE, 8.0, 1, 'Manual Test', 'Test sync entry', 'approved', 'sync_test', datetime.now().isoformat())
    )
    conn.commit()
    print('Inserted approved timesheet for', EMPLOYEE_ID, WORK_DATE)

# Ensure employee days_worked field exists
c.execute('SELECT employee_id, days_worked FROM employees WHERE employee_id = ?', (EMPLOYEE_ID,))
emp = c.fetchone()
if emp:
    print('Employee record found:', dict(emp))
else:
    print('Employee record not found for', EMPLOYEE_ID)

# Print payroll details before sync
print('\nPayroll details before sync:')
for row in c.execute('''
SELECT pd.id, pd.employee_id, pd.days_worked, pd.gross_pay, pd.net_pay, pr.payroll_period, pr.pay_date
FROM payroll_details pd
JOIN payroll_runs pr ON pd.payroll_run_id = pr.id
WHERE pd.employee_id = ? AND strftime('%Y', pr.pay_date) = ? AND strftime('%m', pr.pay_date) = ?
''', (EMPLOYEE_ID, str(YEAR), f'{MONTH:02d}')).fetchall():
    print(dict(row))

conn.close()

# Call sync function from main
import main
print('\nCalling sync_payroll_details_with_timesheets...')
result = main.sync_payroll_details_with_timesheets(EMPLOYEE_ID, MONTH, YEAR)
print('Sync result:', result)

# Re-open DB and print payroll details after sync
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
c = conn.cursor()
print('\nPayroll details after sync:')
for row in c.execute('''
SELECT pd.id, pd.employee_id, pd.days_worked, pd.basic_salary_current_month, pd.housing_allowance, pd.transportation_allowance, pd.total_allowances, pd.gross_pay, pd.total_deductions, pd.net_pay, pr.payroll_period, pr.pay_date, pd.updated_at
FROM payroll_details pd
JOIN payroll_runs pr ON pd.payroll_run_id = pr.id
WHERE pd.employee_id = ? AND strftime('%Y', pr.pay_date) = ? AND strftime('%m', pr.pay_date) = ?
''', (EMPLOYEE_ID, str(YEAR), f'{MONTH:02d}')).fetchall():
    print(dict(row))
conn.close()
