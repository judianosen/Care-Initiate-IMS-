import json
import traceback

try:
    import main
    print('Imported main')
    res = main.finance_schedules_debug_populate()
    try:
        # JSONResponse behaves like dict subclass or has .body
        if hasattr(res, 'body'):
            print('RESPONSE BODY:', res.body)
        else:
            # try to access as dict
            print('RESPONSE:', dict(res))
    except Exception:
        try:
            print('RESPONSE repr:', repr(res))
        except Exception:
            pass
except Exception:
    traceback.print_exc()
