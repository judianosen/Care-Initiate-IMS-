import urllib.request, json, sys
url = 'http://127.0.0.1:8000/admin/create-sample-payroll?token=dev-sample-token&first_name=Auto&last_name=Runner'
try:
    resp = urllib.request.urlopen(url, timeout=10)
    data = resp.read().decode('utf-8')
    status = getattr(resp, 'status', None) or getattr(resp, 'getcode', lambda: None)()
    print('STATUS:', status)
    print('BODY:', data[:2000])
except Exception as e:
    print('Call failed:', repr(e))
    sys.exit(2)
