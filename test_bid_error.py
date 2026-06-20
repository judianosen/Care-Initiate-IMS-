"""
Test script to capture the actual error from the competitive bid analysis route
"""
import requests
import json
import time
from pathlib import Path

# Add the main app directory to path
import sys
sys.path.insert(0, r"c:\Users\Administrator\Desktop\ngo_accounting_v7")

# Import from the main app
from fastapi.testclient import TestClient
from main import app

# Create a test client
client = TestClient(app)

print("=" * 80)
print("Testing /procurement/competitive-bid-analysis route")
print("=" * 80)

# First, test with TestClient (programmatic)
print("\n1. Testing with TestClient (programmatic):")
try:
    response = client.get("/procurement/competitive-bid-analysis")
    print(f"   Status Code: {response.status_code}")
    if response.status_code != 200:
        print(f"   Response Body: {response.text[:500]}")
        # Try to extract error details
        try:
            data = response.json()
            print(f"   Error Detail: {json.dumps(data, indent=2)}")
        except:
            print(f"   Response (non-JSON): {response.text}")
except Exception as e:
    print(f"   ERROR: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()

# Also test with browser-like headers (that might trigger the error)
print("\n2. Testing with browser-like headers:")
try:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    }
    response = client.get("/procurement/competitive-bid-analysis", headers=headers)
    print(f"   Status Code: {response.status_code}")
    if response.status_code != 200:
        print(f"   Response Body: {response.text[:1000]}")
        try:
            data = response.json()
            print(f"   Error Detail: {json.dumps(data, indent=2)}")
        except:
            pass
except Exception as e:
    print(f"   ERROR: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 80)
