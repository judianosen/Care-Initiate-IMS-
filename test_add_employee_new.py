#!/usr/bin/env python3
"""Test adding a new employee"""

from fastapi.testclient import TestClient
from main import app
import sqlite3

client = TestClient(app)

# First, check what employees exist
conn = sqlite3.connect("ngo.db")
c = conn.cursor()
c.execute("SELECT COUNT(*) FROM employees")
count = c.fetchone()[0]
print(f"Employees before test: {count}")
conn.close()

# Test POST /add-employee with a unique ID
form_data = {
    "employee_id": "EMP-NEW-001",
    "employment_type": "Full-time",
    "first_name": "Test",
    "last_name": "Employee",
    "email": "test@example.com",
    "phone": "555-1234",
    "hire_date": "2024-01-01",
    "basic_salary": "50000",
}

print(f"\nTesting POST /add-employee with employee_id: {form_data['employee_id']}")
response = client.post("/add-employee", data=form_data)
print(f"Response status: {response.status_code}")

if response.status_code in [200, 303]:
    print("✓ POST successful")
    if "Employee ID already exists" in response.text:
        print("✗ But still got error message")
        print(response.text[1000:2000])
    else:
        print("✓ No error message")
else:
    print(f"✗ Got status {response.status_code}")
    if "already exists" in response.text.lower():
        print("Error message mentions 'already exists'")
        
# Check again
conn = sqlite3.connect("ngo.db")
c = conn.cursor()
c.execute("SELECT COUNT(*) FROM employees WHERE employee_id = ?", ("EMP-NEW-001",))
exists = c.fetchone()[0] > 0
c.execute("SELECT COUNT(*) FROM employees")
count = c.fetchone()[0]
print(f"\nEmployees after test: {count}")
if exists:
    print("✓ New employee was added to database")
else:
    print("✗ New employee was NOT added to database")
conn.close()
