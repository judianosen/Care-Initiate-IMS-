import requests
from bs4 import BeautifulSoup

url = 'http://127.0.0.1:8002/procurement/requests'
try:
    r = requests.get(url, timeout=10)
    print('STATUS', r.status_code)
    html = r.text
    # Simple parse for links to /procurement/requests/<id>
    soup = BeautifulSoup(html, 'html.parser')
    links = soup.find_all('a')
    ids = set()
    for a in links:
        href = a.get('href', '')
        if href and href.startswith('/procurement/requests/'):
            parts = href.split('/')
            if len(parts) >= 4 and parts[3].isdigit():
                ids.add(int(parts[3]))
    print('Found ids:', sorted(ids))
except Exception as e:
    print('ERR', e)
