import os
import sys

# Ensure project root is importable when running this script from the scripts/ folder
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from main import _create_missing_tables, get_db


if __name__ == '__main__':
    try:
        with get_db() as conn:
            _create_missing_tables(conn)
        print('Tables ensured')
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise
