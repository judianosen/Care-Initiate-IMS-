#!/usr/bin/env python3
import sqlite3

EMPLOYEE_ID = 'CR-005'
DB = 'ngo.db'

print(f"Starting deletion of all records for {EMPLOYEE_ID}...")
print("=" * 70)

conn = sqlite3.connect(DB)
c = conn.cursor()

# Delete from payroll_details (5 records)
print("\n1. Deleting payroll_details...")
c.execute("DELETE FROM payroll_details WHERE employee_id = ?", (EMPLOYEE_ID,))
deleted = c.rowcount
print(f"   Deleted {deleted} payroll_details records")

# Delete from timesheets (5 records)
print("\n2. Deleting timesheets...")
c.execute("DELETE FROM timesheets WHERE employee_id = ?", (EMPLOYEE_ID,))
deleted = c.rowcount
print(f"   Deleted {deleted} timesheet records")

# Delete from leave_requests
print("\n3. Deleting leave_requests...")
c.execute("DELETE FROM leave_requests WHERE employee_id = ?", (EMPLOYEE_ID,))
deleted = c.rowcount
print(f"   Deleted {deleted} leave request records")

# Delete from employee_salary_structure
print("\n4. Deleting employee_salary_structure...")
c.execute("DELETE FROM employee_salary_structure WHERE employee_id = ?", (EMPLOYEE_ID,))
deleted = c.rowcount
print(f"   Deleted {deleted} salary structure records")

# Delete from users (2 records - admin and testuser linked to CR-005)
print("\n5. Deleting users...")
c.execute("DELETE FROM users WHERE employee_id = ?", (EMPLOYEE_ID,))
deleted = c.rowcount
print(f"   Deleted {deleted} user records")

# Delete from employees (1 record)
print("\n6. Deleting from employees...")
c.execute("DELETE FROM employees WHERE employee_id = ?", (EMPLOYEE_ID,))
deleted = c.rowcount
print(f"   Deleted {deleted} employee record")

conn.commit()
conn.close()

print("\n" + "=" * 70)
print(f"✓ All records for {EMPLOYEE_ID} have been successfully deleted!")
print("=" * 70)
