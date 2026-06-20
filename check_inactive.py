import sqlite3

conn = sqlite3.connect('C:/Users/Administrator/Desktop/ngo_accounting_v7/ngo.db')
cur = conn.cursor()

inactive_ids = ['CR-003', 'CR-002', 'CR-0010']
print('Checking related records for inactive employees:')

for emp_id in inactive_ids:
    print(f'\nEmployee {emp_id}:')
    salary_count = cur.execute('SELECT COUNT(*) FROM employee_salary_structure WHERE employee_id = ?', (emp_id,)).fetchone()[0]
    timesheet_count = cur.execute('SELECT COUNT(*) FROM timesheets WHERE employee_id = ?', (emp_id,)).fetchone()[0]
    leave_count = cur.execute('SELECT COUNT(*) FROM leave_requests WHERE employee_id = ?', (emp_id,)).fetchone()[0]
    payroll_count = cur.execute('SELECT COUNT(*) FROM payroll_details WHERE employee_id = ?', (emp_id,)).fetchone()[0]
    user_count = cur.execute('SELECT COUNT(*) FROM users WHERE employee_id = ?', (emp_id,)).fetchone()[0]
    
    print(f'  Salary structure: {salary_count}')
    print(f'  Timesheets: {timesheet_count}')
    print(f'  Leave requests: {leave_count}')
    print(f'  Payroll details: {payroll_count}')
    print(f'  Users linked: {user_count}')

conn.close()