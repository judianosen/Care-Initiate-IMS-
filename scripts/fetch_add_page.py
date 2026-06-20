import requests

try:
    r = requests.get('http://127.0.0.1:8002/procurement/requests/add', timeout=10)
    print('STATUS', r.status_code)
    print(r.text[:800])
except Exception as e:
    print('ERR', e)
