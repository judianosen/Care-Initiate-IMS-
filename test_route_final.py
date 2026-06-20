import os
import sys

os.chdir(r'C:/Users/Administrator/Desktop/ngo_accounting_v7'.replace('/', '\\'))
sys.path.insert(0, os.getcwd())

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)
response = client.get('/procurement/competitive-bid-analysis')

print("=" * 80)
print(f"Status Code: {response.status_code}")
print("=" * 80)

if response.status_code != 200:
    print("\nERROR - Non-200 status!")
    print("\nResponse:")
    print(response.text[:3000])
else:
    print("\nSUCCESS")
    # Check for the vendor names in output
    if 'vendorNames' in response.text:
        print("Found vendorNames in response")
        # Find the line with vendorNames
        for line in response.text.split('\n'):
            if 'vendorNames' in line:
                print(f"  {line[0:200]}")
