import io
import sqlite3
import urllib.request
import urllib.error
import urllib.parse
import http.cookiejar

DB_PATH = r"C:\Users\Administrator\Desktop\ngo_accounting_v7\ngo.db"
BASE_URL = "http://127.0.0.1:8000"

print("Starting improved live QR login endpoint test...")
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
rows = conn.execute('SELECT employee_id, first_name, last_name FROM employees WHERE employee_id IS NOT NULL LIMIT 5').fetchall()
if not rows:
    raise SystemExit("No employee records found")
for i, r in enumerate(rows, start=1):
    print(f"{i}: {r['employee_id']} - {r['first_name']} {r['last_name']}")
employee_id = rows[0]['employee_id']
print(f"Using employee_id: {employee_id}")

# Generate QR image
url = f"{BASE_URL}/generate-qr/{urllib.parse.quote(employee_id)}"
print(f"Requesting URL: {url}")
request = urllib.request.Request(url)
with urllib.request.urlopen(request) as response:
    print('generate-qr status', response.status)
    print('content-type', response.getheader('Content-Type'))
    data = response.read()
    print('bytes received', len(data))
    print('png header', data[:8])

# Read generated token from DB
row = conn.execute(
    'SELECT id, token, expires_at, is_used FROM qr_login_tokens WHERE employee_id = ? ORDER BY id DESC LIMIT 1',
    (employee_id,),
).fetchone()
if not row:
    raise SystemExit('No token found after QR generation')
print('Token row:', dict(row))
if row['is_used']:
    raise SystemExit('Token unexpectedly already used')
token = row['token']

# Perform login request with cookies and no redirect following
class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, hdrs):
        inf = fp.read()
        return urllib.response.addinfourl(io.BytesIO(inf), hdrs, req.full_url, code)
    def http_error_303(self, req, fp, code, msg, hdrs):
        inf = fp.read()
        return urllib.response.addinfourl(io.BytesIO(inf), hdrs, req.full_url, code)

cookie_jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(cookie_jar),
    NoRedirectHandler(),
)
login_url = f"{BASE_URL}/qr-login/{urllib.parse.quote(employee_id)}/{urllib.parse.quote(token)}"
print(f"Requesting login URL: {login_url}")
request = urllib.request.Request(login_url)
try:
    response = opener.open(request)
    print('qr-login status', response.status)
    print('response url', response.geturl())
    print('headers:')
    for k, v in response.getheaders():
        print(f'  {k}: {v}')
    body = response.read().decode('utf-8', errors='ignore')
    print('body len', len(body))
    print('body head:')
    print(body[:800])
    print('contains logout:', 'logout' in body.lower())
    print('contains profile:', 'profile' in body.lower())
    print('contains employee-portal:', 'employee-portal' in body.lower())
    print('contains login:', 'login' in body.lower())
except urllib.error.HTTPError as e:
    print('HTTPError status', e.code)
    print('headers:')
    for k, v in e.headers.items():
        print(f'  {k}: {v}')
    body = e.read().decode('utf-8', errors='ignore')
    print('body head:')
    print(body[:800])
    raise
finally:
    conn.close()

print('Cookies:', list(cookie_jar))
print('Done.')
