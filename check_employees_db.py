#!/usr/bin/env python3
"""Check the employees table for existing data"""

import sqlite3

conn = sqlite3.connect("ngo.db")
c = conn.cursor()

# Check if table exists
c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='employees'")
if not c.fetchone():
    print("✗ Employees table does not exist")
    conn.close()
    exit(1)

print("✓ Employees table exists")

# Get all employees
c.execute("SELECT id, employee_id, first_name, last_name FROM employees")
employees = c.fetchall()

print(f"\nTotal employees in database: {len(employees)}")

if employees:
    print("\nEmployees:")
    for emp_id, emp_code, fname, lname in employees:
        print(f"  - ID: {emp_id}, Code: {emp_code}, Name: {fname} {lname}")
else:
    print("✓ No employees found in database")

# Check the table schema
c.execute("PRAGMA table_info(employees)")
schema = c.fetchall()
print("\nTable schema:")
for col in schema:
    print(f"  - {col[1]}: {col[2]} (NOT NULL: {col[3]})")

# Check for any unique constraints
c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='employees'")
create_sql = c.fetchone()[0]
print("\nTable creation SQL:")
print(create_sql)

conn.close()
