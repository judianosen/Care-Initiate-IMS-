#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')

try:
    # Try to parse the main.py file
    with open('main.py', 'r', encoding='utf-8') as f:
        code = f.read()
    compile(code, 'main.py', 'exec')
    print("✓ Syntax is valid!")
except SyntaxError as e:
    print(f"✗ Syntax error at line {e.lineno}")
    print(f"  {e.msg}")
    if e.text:
        print(f"  {e.text.strip()}")
except Exception as e:
    print(f"✗ Error: {e}")
