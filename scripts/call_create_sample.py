import urllib.request
import json
url = 'http://127.0.0.1:8002/admin/create-sample-payroll?token=dev-sample-token'
req = urllib.request.Request(url, method='POST')
try:
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = resp.read().decode('utf-8')
        print(data)
except Exception as e:
    print('ERROR', e)
