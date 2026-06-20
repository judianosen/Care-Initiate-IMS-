import traceback
import sys
import os

# Ensure project root is on sys.path so we can import main from scripts folder
proj_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if proj_root not in sys.path:
    sys.path.insert(0, proj_root)

try:
    import main
    print('IMPORT_OK')
except Exception:
    print('IMPORT_ERROR')
    traceback.print_exc()
