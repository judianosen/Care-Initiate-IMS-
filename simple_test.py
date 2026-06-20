#!/usr/bin/env python
import os
import sys

# Check template file
template_path = r"C:\Users\Administrator\Desktop\ngo_accounting_v7\templates\procurement_competitive_bid_analysis.html"
print(f"Template file exists: {os.path.exists(template_path)}")
print(f"Template path: {template_path}")

# List files with 'bid' in name
templates_dir = r"C:\Users\Administrator\Desktop\ngo_accounting_v7\templates"
bid_files = [f for f in os.listdir(templates_dir) if 'bid' in f.lower()]
print(f"\nFiles with 'bid' in name: {bid_files}")

# Check all procure files
procure_files = [f for f in os.listdir(templates_dir) if 'procure' in f.lower()]
print(f"\nFiles with 'procure' in name: {procure_files}")

# Now try to import and test the route
sys.path.insert(0, r"C:\Users\Administrator\Desktop\ngo_accounting_v7")

try:
    from fastapi.testclient import TestClient
    from main import app
    
    client = TestClient(app)
    response = client.get("/procurement/competitive-bid-analysis")
    
    print(f"\n{'='*80}")
    print(f"Status Code: {response.status_code}")
    print(f"{'='*80}")
    
    if response.status_code != 200:
        print("ERROR RESPONSE:")
        print(response.text[:2000])
    else:
        print("SUCCESS - Status 200 OK")
        if len(response.text) > 0:
            print(f"Response length: {len(response.text)} chars")
    
except Exception as e:
    import traceback
    print(f"\nException during test: {type(e).__name__}")
    print(f"Message: {e}")
    print("\nFull traceback:")
    traceback.print_exc()
