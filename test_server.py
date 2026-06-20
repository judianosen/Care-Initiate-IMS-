#!/usr/bin/env python
import os
import subprocess
import time
import requests
import signal
import sys

# Set environment variables
os.environ['DIRECT_URL'] = 'postgresql://postgres.qlwpckqzsispkjmcjzyj:TempPass2026ABC@aws-0-eu-west-1.pooler.supabase.com:5432/postgres'
os.environ['PORT'] = '8003'

print("Starting server...")
proc = subprocess.Popen([sys.executable, 'main.py'], 
                       stdout=subprocess.PIPE, 
                       stderr=subprocess.PIPE,
                       cwd=os.getcwd())

# Wait for startup
time.sleep(6)

try:
    print("Testing /test-db endpoint...")
    response = requests.get('http://localhost:8003/test-db', timeout=10)
    print(f"Status: {response.status_code}")
    print(f"Response: {response.text}")
except Exception as e:
    print(f"Error: {e}")
finally:
    print("Stopping server...")
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except:
        proc.kill()
