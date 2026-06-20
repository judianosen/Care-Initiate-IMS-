#!/usr/bin/env python3

import os
import sys
from pathlib import Path

# Add current directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from fastapi.templating import Jinja2Templates
    from fastapi import Request
    import sqlite3

    # Set up templates
    script_dir = os.path.dirname(os.path.abspath(__file__))
    templates = Jinja2Templates(directory=os.path.join(script_dir, "templates"))

    # Define format_currency
    def format_currency(value):
        try:
            return f"₦{float(value):,.2f}"
        except (ValueError, TypeError):
            return str(value)

    templates.env.filters["format_currency"] = format_currency
    templates.env.globals["format_currency"] = format_currency

    # Test data
    employee_dict = {
        'id': 1,
        'employee_id': 'johnmanager',
        'first_name': 'John',
        'last_name': 'Manager',
        'full_name': 'John Manager',
        'email': 'john@example.com',
        'phone': '123-456-7890',
        'department': 'Management',
        'position': 'Manager',
        'designation': 'Senior Manager',
        'employment_type': 'Full-time',
        'hire_date': '2023-01-01',
        'date_of_birth': '1980-01-01',
        'basic_salary': 50000.0,
        'address': '123 Main St'
    }

    # Mock request
    class MockRequest:
        pass

    request = MockRequest()

    # Try to render template
    result = templates.TemplateResponse("portal_profile.html", {
        "request": request,
        "employee": employee_dict,
        "attendence": {},
        "leave_requests": [],
    })

    print("Template rendering successful!")
    print("Response type:", type(result))

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()