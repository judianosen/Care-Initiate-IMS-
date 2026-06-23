import http.cookiejar, urllib.request, urllib.parse, os

BASE = 'http://127.0.0.1:8001'
LOGIN = BASE + '/login'
SCHEDULES = BASE + '/payment-schedules'
PAYE = BASE + '/payment-schedules/paye'

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

# default admin created by app on first run (may exist)
username = 'admin'
password = 'Admin_test'
test_token = os.getenv('TEST_LOGIN_TOKEN', 'letmein')

print('Attempting login as', username)
data = urllib.parse.urlencode({'username': username, 'password': password, 'test_token': test_token}).encode('utf-8')
req = urllib.request.Request(LOGIN, data=data)
try:
    resp = opener.open(req, timeout=5)
    print('Login response code:', resp.getcode())
except Exception as e:
    print('Login request failed:', e)

# Fetch schedules main page
try:
    r = opener.open(SCHEDULES, timeout=5)
    body = r.read().decode('utf-8', errors='replace')
    with open(os.path.join(os.path.dirname(__file__), 'fetched_schedules_after_login.html'), 'w', encoding='utf-8') as f:
        f.write(body)
    print('Saved fetched_schedules_after_login.html', len(body), 'bytes')
except Exception as e:
    print('Fetch schedules failed:', e)

# Fetch PAYE fragment
try:
    r = opener.open(PAYE + '?run_id=3', timeout=5)
    body = r.read().decode('utf-8', errors='replace')
    with open(os.path.join(os.path.dirname(__file__), 'fetched_paye_after_login.html'), 'w', encoding='utf-8') as f:
        f.write(body)
    print('Saved fetched_paye_after_login.html', len(body), 'bytes')
except Exception as e:
    print('Fetch PAYE fragment failed:', e)
