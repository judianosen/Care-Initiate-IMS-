#!/usr/bin/env python3
"""Save response to file with proper encoding"""

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

form_data = {
    "employee_id": "EMP-NEW-005",
    "employment_type": "Full-time",
    "first_name": "Test5",
    "last_name": "Employee5",
    "email": "test5@example.com",
    "phone": "555-5555",
    "hire_date": "2024-05-01",
    "basic_salary": "70000",
}

response = client.post("/add-employee", data=form_data)

# Save response to file with UTF-8 encoding
with open("add_employee_response.html", "w", encoding="utf-8") as f:
    f.write(response.text)

print(f"Response saved to add_employee_response.html")
print(f"Status code: {response.status_code}")
print(f"Response length: {len(response.text)} bytes")

# Find error in response
lines = response.text.split('\n')
for i, line in enumerate(lines):
    if 'error' in line.lower() and i < 100:
        print(f"Line {i}: {line.strip()[:150]}")
