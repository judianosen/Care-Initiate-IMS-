import urllib.request
import urllib.parse
from urllib.error import HTTPError

print('TEST START')

url = 'http://127.0.0.1:8002/portal/login'
print('GET', url)
try:
    with urllib.request.urlopen(url) as r:
        print('GET status', r.status)
        body = r.read().decode('utf-8')
        print('GET body prefix:', body[:300].replace('\n', ' '))
except Exception as e:
    print('GET failed', e)

print('POST', url)
data = urllib.parse.urlencode({'email': 'staff@uromi.org', 'password': 'Staff1234'}).encode('utf-8')
req = urllib.request.Request(url, data=data, method='POST')
req.add_header('Content-Type', 'application/x-www-form-urlencoded')
try:
    with urllib.request.urlopen(req) as r:
        print('POST status', r.status)
        print('POST url', r.geturl())
        body = r.read().decode('utf-8')
        print('POST body prefix:', body[:300].replace('\n', ' '))
except HTTPError as e:
    print('POST error', e.code, e.reason)
    print(e.read().decode('utf-8')[:500])
