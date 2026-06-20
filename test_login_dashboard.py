import urllib.request
import urllib.parse
import http.cookiejar

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

login_url = 'http://127.0.0.1:8003/login'
dashboard_url = 'http://127.0.0.1:8003/dashboard'

login_data = urllib.parse.urlencode({'username': 'admin', 'password': 'Admin1234!'}).encode('utf-8')
req = urllib.request.Request(login_url, data=login_data, method='POST')
req.add_header('Content-Type', 'application/x-www-form-urlencoded')

try:
    resp = opener.open(req, timeout=10)
    print('Login response URL:', resp.geturl())
    print('Login status code:', resp.getcode())
    for k, v in resp.getheaders():
        if k.lower() == 'set-cookie':
            print('Set-Cookie:', v)
    # Try dashboard
    resp2 = opener.open(dashboard_url, timeout=10)
    print('\nDashboard response URL:', resp2.geturl())
    print('Dashboard status code:', resp2.getcode())
    content = resp2.read(800).decode('utf-8', errors='replace')
    print('\nDashboard content snippet:\n', content[:800])
except urllib.error.HTTPError as e:
    print('HTTPError:', e.code)
    try:
        body = e.read().decode('utf-8', errors='replace')
        print('Body snippet:', body[:800])
    except Exception:
        pass
except Exception as e:
    print('Error:', e)
