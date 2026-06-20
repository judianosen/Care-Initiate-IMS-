#!/usr/bin/env python3
"""Test adding a new employee - detailed output"""

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

form_data = {
    "employee_id": "EMP-NEW-002",
    "employment_type": "Full-time",
    "first_name": "Test2",
    "last_name": "Employee2",
    "email": "test2@example.com",
    "phone": "555-5678",
    "hire_date": "2024-02-01",
    "basic_salary": "55000",
}

print(f"Testing POST /add-employee with employee_id: {form_data['employee_id']}")
response = client.post("/add-employee", data=form_data)
print(f"Response status: {response.status_code}")
print(f"Response headers: {dict(response.headers)}")

# Check if redirect
if response.status_code == 303:
    print(f"Redirect to: {response.headers.get('location')}")
else:
    # Check for error in response
    if "error" in response.text.lower():
        print("✗ Error found in response")
        # Extract error message
        import re
        match = re.search(r'<div[^>]*class="[^"]*error[^"]*"[^>]*>([^<]+)</div>', response.text)
        if match:
            print(f"  Error: {match.group(1)}")
        else:
            # Try to find Python error
            if "traceback" in response.text.lower():
                lines = response.text.split('\n')
                for i, line in enumerate(lines):
                    if 'error' in line.lower() or 'traceback' in line.lower():
                        print(f"  {line.strip()}")
    else:
        print("✓ No error in response")
        print(f"Response length: {len(response.text)} bytes")
