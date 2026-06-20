import sqlite3

conn = sqlite3.connect('ngo.db')
conn.row_factory = sqlite3.Row
c = conn.cursor()

print('Employees:')
for row in c.execute("SELECT * FROM employees WHERE employee_id = 'CR-005'").fetchall():
    print(dict(row))

print('\nUsers:')
for row in c.execute("SELECT * FROM users WHERE employee_id = 'CR-005'").fetchall():
    print(dict(row))

print('\nTimesheets:')
for row in c.execute("SELECT * FROM timesheets WHERE employee_id = 'CR-005'").fetchall():
    print(dict(row))

print('\nPayroll details:')
for row in c.execute("SELECT pd.*, pr.payroll_period, pr.pay_date FROM payroll_details pd JOIN payroll_runs pr ON pd.payroll_run_id = pr.id WHERE pd.employee_id = 'CR-005'").fetchall():
    print(dict(row))

print('\nLeave requests:')
for row in c.execute("SELECT * FROM leave_requests WHERE employee_id = 'CR-005'").fetchall():
    print(dict(row))

conn.close()
