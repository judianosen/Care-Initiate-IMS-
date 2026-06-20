import requests
try:
    r = requests.get('http://localhost:8000/chart-of-accounts', timeout=5)
    print("Status Code:", r.status_code)
    if r.status_code != 200:
        print("\nError Response:")
        print(r.text[:3000])
except Exception as e:
    print(f"Error: {e}")
