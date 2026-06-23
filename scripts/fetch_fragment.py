import urllib.request, os
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
out_path = os.path.join(project_root, 'scripts', 'net_salary_fragment.html')
url = 'http://127.0.0.1:8000/payment-schedules/net-salary'
try:
    resp = urllib.request.urlopen(url, timeout=10)
    data = resp.read().decode('utf-8', errors='replace')
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(data)
    print('Fetched', len(data), 'bytes; saved to', out_path)
except Exception as e:
    print('Fetch failed:', e)
    raise
