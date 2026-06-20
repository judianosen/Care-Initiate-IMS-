#!/usr/bin/env python3
import sqlite3
import os

# Try different database files
db_files = ['ngo.db', 'ngo_accounting.db', 'ngo_system_v7.db']
found_db = None

print("="*70)
print("CHECKING FOR VALID DATABASE FILES")
print("="*70)

for db in db_files:
    if os.path.exists(db):
        try:
            conn = sqlite3.connect(db)
            c = conn.cursor()
            c.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in c.fetchall()]
            
            print(f"\n{db}: EXISTS")
            print(f"  Tables: {len(tables)}")
            
            if 'payroll_details' in tables:
                c.execute('SELECT COUNT(*) as cnt FROM payroll_details')
                count = c.fetchone()[0]
                print(f"  payroll_details records: {count} ✓")
                found_db = db
            
            if 'timesheets' in tables:
                c.execute('SELECT COUNT(*) as cnt FROM timesheets')
                count = c.fetchone()[0]
                print(f"  timesheets records: {count} ✓")
            
            conn.close()
        except Exception as e:
            print(f"\n{db}: ERROR - {e}")
    else:
        print(f"\n{db}: NOT FOUND")

if not found_db:
    print("\n" + "="*70)
    print("ERROR: No database with payroll_details table found!")
    print("="*70)
    exit(1)

print("\n" + "="*70)
print(f"USING DATABASE: {found_db}")
print("="*70)

conn = sqlite3.connect(found_db)
conn.row_factory = sqlite3.Row
c = conn.cursor()

# Check table structure
print("\nPayroll Details Columns:")
c.execute('PRAGMA table_info(payroll_details)')
for col in c.fetchall():
    print(f"  - {col[1]} ({col[2]})")

# Get sample data
print('\n' + "="*70)
print("SAMPLE PAYROLL VS TIMESHEET DATA")
print("="*70)

c.execute('''
SELECT DISTINCT pd.employee_id
FROM payroll_details pd
LIMIT 2
''')

for emp_row in c.fetchall():
    emp_id = emp_row['employee_id']
    print(f"\n--- Employee: {emp_id} ---")
    
    # Get latest payroll record
    c.execute('''
    SELECT pd.id, pd.days_worked, pd.gross_pay, pd.net_pay, pr.payroll_period, pr.pay_date, pd.updated_at, pd.created_at
    FROM payroll_details pd
    JOIN payroll_runs pr ON pd.payroll_run_id = pr.id
    WHERE pd.employee_id = ?
    ORDER BY pd.created_at DESC
    LIMIT 1
    ''', (emp_id,))
    
    payroll = c.fetchone()
    if payroll:
        print(f"Payroll Record ID: {payroll['id']}")
        print(f"  Period: {payroll['payroll_period']}")
        print(f"  Pay Date: {payroll['pay_date']}")
        print(f"  Days Worked (Payroll): {payroll['days_worked']}")
        print(f"  Gross Pay: {payroll['gross_pay']}")
        print(f"  Net Pay: {payroll['net_pay']}")
        print(f"  Created: {payroll['created_at']}")
        print(f"  Updated: {payroll['updated_at']}")
        
        # Get timesheet data for same month
        period = payroll['payroll_period']
        year_month = period[:7] if len(period) >= 7 else period
        
        c.execute('''
        SELECT COUNT(DISTINCT work_date) as unique_days, COUNT(*) as total_entries, SUM(hours_worked)/8.0 as equivalent_days
        FROM timesheets
        WHERE employee_id = ? AND strftime('%Y-%m', work_date) = ? AND status = 'approved'
        ''', (emp_id, year_month))
        
        ts_data = c.fetchone()
        if ts_data['equivalent_days'] is not None:
            print(f"\n  Timesheet Data ({year_month}):")
            print(f"    Unique Days: {ts_data['unique_days']}")
            print(f"    Total Entries: {ts_data['total_entries']}")
            print(f"    Equivalent Days (from hours): {ts_data['equivalent_days']:.1f}")
            
            payroll_days = float(payroll['days_worked']) if payroll['days_worked'] else 0
            ts_days = float(ts_data['equivalent_days']) if ts_data['equivalent_days'] else 0
            
            if abs(payroll_days - ts_days) < 0.01:
                print(f"\n  ✓ SYNCHRONIZED: Payroll and Timesheet days match!")
            else:
                print(f"\n  ✗ OUT OF SYNC: Payroll has {payroll_days} days, Timesheet has {ts_days} days")
        else:
            print(f"\n  No approved timesheets for {year_month}")

print('\n' + "="*70)
print("SYNC CHECK COMPLETE")
print("="*70)

conn.close()
