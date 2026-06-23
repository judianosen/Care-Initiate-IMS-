import http.cookiejar, urllib.request, urllib.parse, os
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
out_dir = os.path.join(project_root, 'scripts')
if not os.path.isdir(out_dir):
    os.makedirs(out_dir, exist_ok=True)

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
login_data = urllib.parse.urlencode({'username':'admin','password':'Admin_test'}).encode()
try:
    resp = opener.open('http://127.0.0.1:8001/login', data=login_data)
    print('login status', getattr(resp, 'status', None) or resp.getcode(), 'url->', resp.geturl())
except Exception as e:
    print('login failed:', e)

for path in ['/payroll-processing','/payroll-run/7']:
    try:
        r = opener.open('http://127.0.0.1:8001'+path)
        data = r.read().decode('utf-8', errors='replace')
        fname = os.path.join(out_dir, path.replace('/','_').strip('_') + '.html')
        with open(fname, 'w', encoding='utf-8') as f:
            f.write(data)
        print(path, '->', len(data), 'bytes saved to', fname)
    except Exception as e:
        print(path, 'fetch failed:', e)
        raise
