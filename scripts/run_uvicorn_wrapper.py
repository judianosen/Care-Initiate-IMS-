import sys, os
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

try:
    import importlib
    m = importlib.import_module('main')
    app = getattr(m, 'app')
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=8000)
except Exception as e:
    import traceback
    traceback.print_exc()
    print('Failed to start uvicorn:', e)
