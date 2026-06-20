import urllib.request

url = 'http://127.0.0.1:8002/procurement/competitive-bid-analysis'
req = urllib.request.Request(url)
with urllib.request.urlopen(req, timeout=10) as r:
    data = r.read().decode('utf-8', errors='replace')
    print('STATUS', r.status)
    print(data[:2000])
