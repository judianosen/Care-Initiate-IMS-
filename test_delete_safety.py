#!/usr/bin/env python3
"""
Test the new employee deletion safety check
"""
import sys
sys.path.append('.')
import main

# Test the check_employee_related_records function
print("Testing employee deletion safety checks...")
print("=" * 70)

# Check for an employee with records (CR-0002 should have some)
emp_id = 'CR-0002'
print(f"\nChecking related records for employee: {emp_id}")
records = main.check_employee_related_records(emp_id)
print(f"  Timesheets: {records['timesheets']}")
print(f"  Payroll Details: {records['payroll_details']}")
print(f"  Leave Requests: {records['leave_requests']}")
print(f"  Salary Structure: {records['salary_structure']}")
print(f"  User Accounts: {records['users']}")
print(f"  Total Related Records: {records['total_related_records']}")

if records['total_related_records'] > 0:
    print(f"\n✓ PROTECTED: Employee {emp_id} has related records and cannot be deleted.")
    print("  Historical data will be preserved when the employee is deactivated.")
else:
    print(f"\n✓ SAFE: Employee {emp_id} has no related records and can be safely deleted.")

print("\n" + "=" * 70)
print("Test complete!")
