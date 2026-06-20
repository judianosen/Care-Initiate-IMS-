import http.cookiejar, urllib.request, urllib.parse, sys

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

login_data = urllib.parse.urlencode({'username':'admin','password':'Admin_test'}).encode()
try:
    resp = opener.open('http://127.0.0.1:8000/login', data=login_data, timeout=10)
    print('LOGIN', resp.getcode())
except Exception as e:
    print('LOGIN ERROR', e)

try:
    r = opener.open('http://127.0.0.1:8000/dashboard', timeout=10)
    print('DASH', r.getcode())
    body = r.read().decode('utf-8', errors='replace')
    print(body[:8000])
except Exception as e:
    print('DASH ERROR', e)
    sys.exit(1)
