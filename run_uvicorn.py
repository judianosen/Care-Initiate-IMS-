import sys
sys.path.insert(0, r"c:\Users\Administrator\Desktop\ngo_accounting_v7")

try:
    import uvicorn
except Exception:
    raise

if __name__ == '__main__':
    uvicorn.run('main:app', host='127.0.0.1', port=8000)
