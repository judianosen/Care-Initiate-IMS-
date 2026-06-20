#!/usr/bin/env python3
import sys
import traceback

try:
    import main
    print("SUCCESS: main.py imported successfully")
except Exception as e:
    print("ERROR: Failed to import main.py")
    print("=" * 60)
    traceback.print_exc()
    print("=" * 60)
    sys.exit(1)
