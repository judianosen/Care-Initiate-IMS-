#!/usr/bin/env python3
"""Extract the actual error message"""

from fastapi.testclient import TestClient
from main import app
import re

client = TestClient(app)

form_data = {
    "employee_id": "EMP-NEW-003",
    "employment_type": "Full-time",
    "first_name": "Test3",
    "last_name": "Employee3",
    "email": "test3@example.com",
    "phone": "555-9999",
    "hire_date": "2024-03-01",
    "basic_salary": "60000",
}

response = client.post("/add-employee", data=form_data)

# Search for error messages
if "Employee ID already" in response.text:
    print("Found: 'Employee ID already exists'")
elif "Error" in response.text or "error" in response.text:
    # Find error messages in various formats
    patterns = [
        r'<div[^>]*class="[^"]*error[^"]*"[^>]*>([^<]+)</div>',
        r'<span[^>]*class="[^"]*error[^"]*"[^>]*>([^<]+)</span>',
        r'<p[^>]*class="[^"]*error[^"]*"[^>]*>([^<]+)</p>',
        r'alert["\']error["\'][^>]*>([^<]+)<',
        r'Error adding employee: (.+?)(?=<|$)',
        r'sqlite3\.\w+Error: (.+?)(?=<|$)',
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, response.text)
        if matches:
            print(f"Found error messages:")
            for match in matches:
                print(f"  - {match.strip()[:200]}")
            break
else:
    print("No error message found in response")
    
# Look for the form itself
if '<form' in response.text and 'add_employee' in response.text.lower():
    # Extract just the error section
    lines = response.text.split('\n')
    for i, line in enumerate(lines):
        if 'already exists' in line.lower():
            print(f"\nFound in line {i}: {line.strip()}")
        if 'error' in line.lower() and i < 50:  # Early in the form
            print(f"Line {i}: {line.strip()[:100]}")
