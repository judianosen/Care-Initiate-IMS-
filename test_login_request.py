import urllib.request
import urllib.error
from urllib.parse import urlencode

for method, data in [('GET', None), ('POST', {'username': 'test', 'password': 'test', 'role': 'admin'})]:
    url = 'http://127.0.0.1:8001/login'
    print('---', method, url)
    try:
        if data is None:
            resp = urllib.request.urlopen(url)
        else:
            data_bytes = urlencode(data).encode('utf-8')
            req = urllib.request.Request(url, data=data_bytes, method='POST')
            resp = urllib.request.urlopen(req)
        print('status', resp.status)
        print(resp.headers.get('content-type'))
        text = resp.read(500).decode('utf-8', errors='replace')
        print('body snippet:', text[:400])
    except urllib.error.HTTPError as e:
        print('HTTPError', e.code)
        try:
            print(e.read(500).decode('utf-8', errors='replace'))
        except Exception as ex:
            print('body read failed', ex)
    except Exception as e:
        print('Exception', type(e), e)
