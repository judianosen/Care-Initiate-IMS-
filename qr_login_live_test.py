import sqlite3
import urllib.request
import urllib.error
import urllib.parse
import json

DB_PATH = r"C:\Users\Administrator\Desktop\ngo_accounting_v7\ngo.db"
BASE_URL = "http://127.0.0.1:8000"

print("Starting live QR login endpoint test...")
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
cur = conn.execute("SELECT employee_id, first_name, last_name FROM employees WHERE employee_id IS NOT NULL LIMIT 5")
rows = cur.fetchall()
if not rows:
    raise SystemExit("No employee records found in database")
print(f"Found {len(rows)} employee(s)")
for i, r in enumerate(rows, start=1):
    print(f"{i}: {r['employee_id']} - {r['first_name']} {r['last_name']}")

employee_id = rows[0]["employee_id"]
print(f"\nUsing employee_id: {employee_id}")

# Call generate-qr endpoint
url = f"{BASE_URL}/generate-qr/{urllib.parse.quote(employee_id)}"
print(f"Requesting QR generation from {url}")
request = urllib.request.Request(url)
try:
    with urllib.request.urlopen(request) as response:
        status = response.status
        ctype = response.getheader("Content-Type")
        data = response.read()
        print(f"generate-qr status={status}, content-type={ctype}, bytes={len(data)}")
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            print("Received valid PNG image data")
        else:
            print("Warning: response does not start with PNG header")
except urllib.error.HTTPError as e:
    print(f"generate-qr HTTPError: {e.code} {e.reason}")
    print(e.read().decode('utf-8', errors='ignore'))
    raise

# Query DB for latest token for this employee
row = conn.execute(
    "SELECT id, token, expires_at, is_used FROM qr_login_tokens WHERE employee_id = ? ORDER BY id DESC LIMIT 1",
    (employee_id,),
).fetchone()
if not row:
    raise SystemExit("No QR token found for employee after QR generation")
print(f"Latest token row: id={row['id']}, is_used={row['is_used']}, expires_at={row['expires_at']}")
if row['is_used']:
    raise SystemExit("Token is already marked used unexpectedly")

token = row['token']

# Test qr-login endpoint without redirect following
class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, hdrs, newurl):
        return None

opener = urllib.request.build_opener(NoRedirectHandler)
login_url = f"{BASE_URL}/qr-login/{urllib.parse.quote(employee_id)}/{urllib.parse.quote(token)}"
print(f"Requesting QR login URL: {login_url}")
request = urllib.request.Request(login_url)
try:
    response = opener.open(request)
    print(f"qr-login status={response.status}")
    print("Headers:")
    for k, v in response.getheaders():
        print(f"  {k}: {v}")
    body = response.read()
    print(f"Body length: {len(body)}")
    print(body[:500])
except urllib.error.HTTPError as e:
    print(f"qr-login HTTPError: {e.code} {e.reason}")
    print("Headers:")
    for k, v in e.headers.items():
        print(f"  {k}: {v}")
    body = e.read().decode('utf-8', errors='ignore')
    print(body[:1000])
    raise
finally:
    conn.close()

# If we get a redirect, output it
if hasattr(response, 'getheader'):
    location = response.getheader('Location')
    if location:
        print(f"Redirect location: {location}")
    else:
        print("No redirect location returned")

print("Live QR login endpoint test completed.")
