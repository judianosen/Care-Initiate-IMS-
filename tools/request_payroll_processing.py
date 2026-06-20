import http.cookiejar, urllib.request, urllib.parse, sys

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

login_data = urllib.parse.urlencode({'username':'admin','password':'Admin_test','role':'admin'}).encode()
try:
    resp = opener.open('http://127.0.0.1:8000/login', data=login_data, timeout=30)
    print('LOGIN', resp.getcode())
    _ = resp.read()
except Exception as e:
    print('LOGIN ERROR', repr(e))

try:
    r = opener.open('http://127.0.0.1:8000/payroll-processing', timeout=30)
    code = r.getcode()
    print('PAYROLL', code)
    body = r.read().decode('utf-8', errors='replace')
    print(body[:8000])
except Exception as e:
    print('PAYROLL ERROR', repr(e))
    sys.exit(1)
