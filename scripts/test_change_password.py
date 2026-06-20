import requests

session = requests.Session()
login_data = {
    'username': 'admin',
    'password': 'AUx9SF0SsPc',
    'role': 'admin'
}
res = session.post('http://127.0.0.1:8000/login', data=login_data, allow_redirects=False)
print('login', res.status_code, res.headers.get('location'))
res2 = session.get('http://127.0.0.1:8000/change-password', allow_redirects=False)
print('change-password', res2.status_code, res2.headers.get('location'))
print('cookies', session.cookies.get_dict())
print('response headers', res2.headers)
print('response body', res2.text[:500])
