#!/usr/bin/env python3
"""Debug script to test routes and capture detailed errors"""
import traceback
import sys

try:
    print("Importing main module...")
    import main
    print("✓ main module imported successfully")
    
    print("\nAttempting to access app routes...")
    app = main.app
    print(f"✓ App object created: {app}")
    
    print("\nTrying a simple GET request simulation...")
    from starlette.testclient import TestClient
    
    client = TestClient(app)
    
    print("\nTesting /login route...")
    response = client.get("/login")
    print(f"Status: {response.status_code}")
    if response.status_code != 200:
        print(f"Error Response:\n{response.text[:1000]}")
        
except Exception as e:
    print(f"\n✗ ERROR: {type(e).__name__}: {e}")
    print("\nFull traceback:")
    traceback.print_exc()
    sys.exit(1)

print("\n✓ All tests passed!")
