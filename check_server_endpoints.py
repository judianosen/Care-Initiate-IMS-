import requests

urls = [
    'http://127.0.0.1:8002/status',
    'http://127.0.0.1:8002/admin/workflows',
    'http://127.0.0.1:8002/procurement/inbox',
]

for u in urls:
    try:
        r = requests.get(u, timeout=5)
        print(u, r.status_code, len(r.text))
        if r.status_code != 200:
            print('  location=', r.headers.get('location'))
            print('  body=', r.text[:200])
    except Exception as e:
        print(u, 'ERROR', e)
