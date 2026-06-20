import httpx
r = httpx.get('http://127.0.0.1:8000/portal/timesheet', timeout=10.0)
print('STATUS', r.status_code)
print(r.text)
