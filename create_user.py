import requests
import json

url = "http://localhost:8003/debug-insert-user"
try:
    response = requests.post(url, timeout=10)
    data = response.json()
    print(json.dumps(data, indent=2))
    if data.get('inserted'):
        print("\n✓ Test user created successfully!")
        print("Login credentials:")
        print("  Username: johnmanager")
        print("  Password: Test1234")
    else:
        print(f"\n✗ Failed to create user: {data.get('error')}")
except Exception as e:
    print(f"Error: {e}")
