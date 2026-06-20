#!/usr/bin/env python
import traceback
import sys
sys.path.insert(0, r'c:\Users\Administrator\Desktop\ngo_accounting_v7')

try:
    from fastapi.testclient import TestClient
    from main import app
    
    print("App loaded successfully")
    client = TestClient(app)
    
    print("Testing GET /procurement/competitive-bid-analysis...")
    response = client.get('/procurement/competitive-bid-analysis')
    print(f"Status Code: {response.status_code}")
    if response.status_code != 200:
        print(f"Response: {response.text[:1000]}")
    else:
        print("Success!")
        print(response.text[:500])

    print("\nTesting GET /procurement/competitive-bid-analysis?id=4 without login...")
    response = client.get('/procurement/competitive-bid-analysis?id=4')
    print(f"Status Code: {response.status_code}")
    if response.status_code != 200:
        print(f"Response: {response.text[:1000]}")
    else:
        print("Success!")

    print("\nTesting login and GET /procurement/competitive-bid-analysis?id=4...")
    login_response = client.post('/login', data={'username': 'admin', 'password': 'admin', 'role': 'admin'})
    print(f"Login status: {login_response.status_code}")
    if login_response.status_code not in (200, 303):
        print(f"Login failed: {login_response.text[:1000]}")
    else:
        response = client.get('/procurement/competitive-bid-analysis?id=4')
        print(f"Status Code after login: {response.status_code}")
        if response.status_code != 200:
            print(f"Response: {response.text[:1000]}")
        else:
            print("Success! Logged-in CBA page loaded.")

except Exception as e:
    print(f"ERROR: {e}")
    traceback.print_exc()
