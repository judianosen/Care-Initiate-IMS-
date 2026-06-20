#!/usr/bin/env python3
import sqlite3
from datetime import datetime

# Try different database files
db_files = ['ngo.db', 'ngo_accounting.db', 'ngo_system_v7.db']
conn = None
for db in db_files:
    try:
        conn = sqlite3.connect(db)
        c = conn.cursor()
        c.execute('SELECT 1 FROM sqlite_master LIMIT 1')
        print(f"Using database: {db}\n")
        break
    except sqlite3.OperationalError:
        conn.close()
        continue

if not conn:
    print("ERROR: Could not connect to any database file")
    exit(1)

conn = sqlite3.connect(db_files[0] if conn is None else db)
conn.row_factory = sqlite3.Row
c = conn.cursor()

print("="*70)
print("TESTING TIMESHEET TO PAYROLL SYNCHRONIZATION")
print("="*70)

# Check if we have any payroll_details records
c.execute('SELECT COUNT(*) as cnt FROM payroll_details')
payroll_count = c.fetchone()['cnt']
print(f'\nTotal payroll_details records: {payroll_count}')

# Check if we have any timesheets
c.execute('SELECT COUNT(*) as cnt FROM timesheets')
ts_count = c.fetchone()['cnt']
print(f'Total timesheets records: {ts_count}')

# Check if payroll_details has updated_at column
c.execute('PRAGMA table_info(payroll_details)')
cols = [row[1] for row in c.fetchall()]
print(f'\nPayroll_details columns include "updated_at": {"updated_at" in cols}')
print(f'Payroll_details columns include "days_worked": {"days_worked" in cols}')

# Get a sample of recent data
print('\n' + "="*70)
print("RECENT PAYROLL RECORDS (Last 3)")
print("="*70)
c.execute('''
SELECT pd.id, pd.employee_id, pd.days_worked, pd.gross_pay, pd.net_pay, pr.payroll_period, pd.updated_at
FROM payroll_details pd
JOIN payroll_runs pr ON pd.payroll_run_id = pr.id
ORDER BY pd.created_at DESC
LIMIT 3
''')
records = c.fetchall()
if records:
    for row in records:
        print(f"\nPayroll ID: {row['id']}")
        print(f"  Employee: {row['employee_id']}")
        print(f"  Days Worked: {row['days_worked']}")
        print(f"  Gross Pay: {row['gross_pay']}")
        print(f"  Net Pay: {row['net_pay']}")
        print(f"  Period: {row['payroll_period']}")
        print(f"  Last Updated: {row['updated_at']}")
else:
    print("No payroll records found")

print('\n' + "="*70)
print("RECENT TIMESHEET RECORDS (Last 5)")
print("="*70)
c.execute('''
SELECT id, employee_id, work_date, hours_worked, status, approved_at, approved_by
FROM timesheets
ORDER BY created_at DESC
LIMIT 5
''')
ts_records = c.fetchall()
if ts_records:
    for row in ts_records:
        print(f"\nTimesheet ID: {row['id']}")
        print(f"  Employee: {row['employee_id']}")
        print(f"  Date: {row['work_date']}")
        print(f"  Hours: {row['hours_worked']}")
        print(f"  Status: {row['status']}")
        print(f"  Approved By: {row['approved_by']}")
        print(f"  Approved At: {row['approved_at']}")
else:
    print("No timesheet records found")

# Check aggregated timesheet days for matches
print('\n' + "="*70)
print("MATCHING EMPLOYEE TIMESHEET vs PAYROLL DATA")
print("="*70)
c.execute('''
SELECT DISTINCT pd.employee_id
FROM payroll_details pd
LIMIT 3
''')
employee_ids = [row['employee_id'] for row in c.fetchall()]

if employee_ids:
    for emp_id in employee_ids:
        print(f"\nEmployee: {emp_id}")
        
        # Get latest payroll record
        c.execute('''
        SELECT pd.days_worked, pr.payroll_period, pd.updated_at
        FROM payroll_details pd
        JOIN payroll_runs pr ON pd.payroll_run_id = pr.id
        WHERE pd.employee_id = ?
        ORDER BY pd.created_at DESC
        LIMIT 1
        ''', (emp_id,))
        payroll = c.fetchone()
        
        if payroll:
            period = payroll['payroll_period']
            payroll_days = payroll['days_worked']
            updated = payroll['updated_at']
            print(f"  Payroll Period: {period}")
            print(f"  Payroll Days Worked: {payroll_days}")
            print(f"  Last Updated: {updated}")
            
            # Count approved timesheet days for the same period
            c.execute('''
            SELECT COUNT(*) as days_count, SUM(hours_worked)/8.0 as equivalent_days
            FROM timesheets
            WHERE employee_id = ? AND strftime('%Y-%m', work_date) = ? AND status = 'approved'
            ''', (emp_id, period[:7] if len(period) >= 7 else period))
            ts_data = c.fetchone()
            
            if ts_data and ts_data['equivalent_days']:
                ts_days = ts_data['equivalent_days']
                print(f"  Timesheet Days (Calculated): {ts_days:.1f}")
                print(f"  Sync Status: {'✓ SYNCED' if abs(float(payroll_days or 0) - float(ts_days)) < 0.01 else '✗ OUT OF SYNC'}")
else:
    print("No employee data found in payroll_details")

print('\n' + "="*70)
print("TEST COMPLETE")
print("="*70)
conn.close()
