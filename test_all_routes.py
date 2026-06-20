#!/usr/bin/env python3
"""Test all routes to find which one throws the Jinja2 error"""
import requests
import time

routes = [
    '/login',
    '/dashboard',
    '/chart-of-accounts',
    '/accounts',
    '/add-transaction',
    '/transactions',
    '/vendors',
    '/rfq',
]

print("Testing routes...")
for route in routes:
    try:
        r = requests.get(f'http://localhost:8000{route}', timeout=3)
        status = "✓" if r.status_code == 200 else "✗"
        print(f"{status} {route}: {r.status_code}")
        if r.status_code != 200 and "Jinja2" in r.text:
            print(f"   ERROR: Found Jinja2 error on {route}")
            print(f"   {r.text[:500]}")
    except Exception as e:
        print(f"✗ {route}: {str(e)[:60]}")

print("\nDone!")
