#!/usr/bin/env python3
import http.cookiejar, urllib.request, urllib.parse, sys

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def login(base='http://127.0.0.1:8000'):
    login_data = urllib.parse.urlencode({'username':'admin','password':'Admin_test','role':'admin'}).encode()
    try:
        resp = opener.open(base + '/login', data=login_data, timeout=30)
        print('LOGIN', resp.getcode())
        _ = resp.read()
        return resp.getcode() == 200
    except Exception as e:
        print('LOGIN ERROR', repr(e))
        return False

def get_path(path, base='http://127.0.0.1:8000'):
    try:
        r = opener.open(base + path, timeout=30)
        code = r.getcode()
        body = r.read().decode('utf-8', errors='replace')
        print(path, code, f"(body {len(body)} bytes)")
        return code, body
    except Exception as e:
        print(path, 'ERROR', repr(e))
        return None, None

def main():
    ok = login()
    if not ok:
        print('LOGIN failed — aborting smoke tests')
        sys.exit(2)

    endpoints = ['/payroll-processing', '/payroll', '/dashboard']
    failed = []
    for ep in endpoints:
        code, body = get_path(ep)
        if code != 200:
            failed.append((ep, code))

    if failed:
        print('SMOKE FAILED', failed)
        sys.exit(1)
    print('SMOKE OK')

if __name__ == '__main__':
    main()
