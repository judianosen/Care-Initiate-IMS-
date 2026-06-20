#!/usr/bin/env python3
import sqlite3

conn = sqlite3.connect('ngo.db')
conn.row_factory = sqlite3.Row
c = conn.cursor()

print("="*70)
print("DETAILED SYNC DIAGNOSTICS")
print("="*70)

# Get all employees in payroll_details
print("\n--- EMPLOYEES IN PAYROLL_DETAILS ---")
c.execute('SELECT DISTINCT employee_id FROM payroll_details')
payroll_employees = [row['employee_id'] for row in c.fetchall()]
print(f"Employees: {payroll_employees}")

# Get all employees in timesheets
print("\n--- EMPLOYEES IN TIMESHEETS ---")
c.execute('SELECT DISTINCT employee_id FROM timesheets')
timesheet_employees = [row['employee_id'] for row in c.fetchall()]
print(f"Employees: {timesheet_employees}")

# Try to find matching data
print("\n" + "="*70)
print("LOOKING FOR MATCHING DATA")
print("="*70)

for emp_id in payroll_employees[:2]:
    print(f"\nEmployee ID: {emp_id}")
    
    # Get payroll data
    c.execute('''
    SELECT pr.payroll_period, pr.pay_date, pd.days_worked, pd.gross_pay, pd.created_at, pd.updated_at
    FROM payroll_details pd
    JOIN payroll_runs pr ON pd.payroll_run_id = pr.id
    WHERE pd.employee_id = ?
    ORDER BY pd.created_at DESC
    LIMIT 2
    ''', (emp_id,))
    
    payroll_records = c.fetchall()
    print(f"\nPayroll Records: {len(payroll_records)}")
    for pr in payroll_records:
        print(f"  Period: {pr['payroll_period']}")
        print(f"  Pay Date: {pr['pay_date']}")
        print(f"  Days: {pr['days_worked']}")
        print(f"  Created: {pr['created_at']}")
        print(f"  Updated: {pr['updated_at']}")
    
    # Get timesheet data
    c.execute('''
    SELECT work_date, hours_worked, status, created_at, approved_at
    FROM timesheets
    WHERE employee_id = ?
    ORDER BY work_date DESC
    LIMIT 5
    ''', (emp_id,))
    
    ts_records = c.fetchall()
    print(f"\nTimesheet Records: {len(ts_records)}")
    for ts in ts_records:
        print(f"  Date: {ts['work_date']} | Hours: {ts['hours_worked']} | Status: {ts['status']} | Approved: {ts['approved_at']}")

# Check if updated_at is being populated
print("\n" + "="*70)
print("UPDATED_AT FIELD CHECK")
print("="*70)
c.execute('SELECT COUNT(*) as cnt FROM payroll_details WHERE updated_at IS NOT NULL AND updated_at != created_at')
updated_count = c.fetchone()['cnt']
print(f"Payroll records with different updated_at: {updated_count}")

c.execute('SELECT COUNT(*) as cnt FROM payroll_details WHERE updated_at IS NULL')
null_count = c.fetchone()['cnt']
print(f"Payroll records with NULL updated_at: {null_count}")

# Show function availability
print("\n" + "="*70)
print("SYNC FUNCTION CHECK")
print("="*70)
print("The sync_payroll_details_with_timesheets function is now available in main.py")
print("It will be called when timesheets are approved or rejected")
print("\nTo test the sync:")
print("1. Open the timesheet portal")
print("2. Submit a timesheet as an employee")
print("3. Approve it as an admin")
print("4. The payroll days_worked should be automatically updated")

conn.close()
