#!/usr/bin/env python3
import sys
from pathlib import Path

# Ensure project path
proj = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(proj))

try:
    import main
except Exception as e:
    print('ERROR: failed to import main:', e)
    raise

if __name__ == '__main__':
    try:
        res = main.finance_schedules_debug_populate()
        # JSONResponse from FastAPI can be a dict-like; try to print useful info
        try:
            if hasattr(res, 'body'):
                print('BODY:', res.body)
            else:
                print('RESULT:', dict(res))
        except Exception:
            print('RESULT (repr):', repr(res))
    except Exception as e:
        import traceback
        traceback.print_exc()
        sys.exit(1)
