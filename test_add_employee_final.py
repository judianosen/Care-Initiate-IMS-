#!/usr/bin/env python3
"""Test the /add-employee endpoint after fixes"""

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

print("Testing GET /add-employee...")
response = client.get("/add-employee")
print(f"GET /add-employee status: {response.status_code}")
if response.status_code == 200:
    print("✓ GET /add-employee returns 200")
    if "add_employee.html" in response.text or "Employee ID" in response.text:
        print("✓ Response contains expected template content")
else:
    print(f"✗ Got status {response.status_code}")
    print(response.text[:500])

print("\nTesting POST /add-employee with form data...")
form_data = {
    "employee_id": "EMP001",
    "employment_type": "Full-time",
    "first_name": "John",
    "last_name": "Doe",
    "email": "john@example.com",
    "phone": "555-1234",
    "hire_date": "2024-01-01",
    "basic_salary": "50000",
}

response = client.post("/add-employee", data=form_data)
print(f"POST /add-employee status: {response.status_code}")
if response.status_code in [200, 303]:
    print(f"✓ POST /add-employee returns {response.status_code}")
else:
    print(f"✗ Got status {response.status_code}")
    if response.status_code >= 400:
        print("Error response:")
        print(response.text[:1000])
