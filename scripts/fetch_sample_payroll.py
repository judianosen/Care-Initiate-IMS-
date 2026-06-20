import urllib.request
import urllib.error
import sys
url = 'http://127.0.0.1:8004/admin/create-sample-payroll?token=dev-sample-token'
try:
    with urllib.request.urlopen(url, timeout=15) as r:
        print('STATUS', r.status)
        print(r.read().decode('utf-8'))
except urllib.error.HTTPError as e:
    try:
        body = e.read().decode('utf-8')
    except Exception:
        body = '<no body>'
    print('HTTPERR', e.code)
    print(body)
except Exception as e:
    print('ERR', e)
    sys.exit(1)
