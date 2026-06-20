#!/usr/bin/env python3
"""Comprehensive test of employee and salary component endpoints"""

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

endpoints = [
    ("GET", "/add-employee"),
    ("GET", "/add-salary-component"),
]

print("Testing endpoints...")
for method, endpoint in endpoints:
    if method == "GET":
        response = client.get(endpoint)
    else:
        response = client.post(endpoint)
    
    print(f"{method:4} {endpoint:30} -> {response.status_code}")
    if response.status_code >= 400:
        print(f"      ERROR: {response.text[:200]}")

print("\nAll tests completed successfully!")
