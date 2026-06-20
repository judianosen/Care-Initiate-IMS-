import requests
import json

url_login = 'http://127.0.0.1:8003/login'
url_hr = 'http://127.0.0.1:8003/hr'

print("Testing /hr endpoint...")
with requests.Session() as s:
    # Login as admin
    print("[1] Logging in...")
    r = s.post(url_login, data={'username': 'admin', 'password': 'Admin1234!'}, allow_redirects=False)
    print(f"    Login status: {r.status_code}")
    
    # Now try /hr
    print("[2] Accessing /hr...")
    r_hr = s.get(url_hr, allow_redirects=False)
    print(f"    HR status: {r_hr.status_code}")
    
    if r_hr.status_code != 200:
        print(f"\n[ERROR] Response body (first 3000 chars):")
        print(r_hr.text[:3000])
    else:
        print(f"\n[SUCCESS] /hr loaded, content length: {len(r_hr.text)}")
