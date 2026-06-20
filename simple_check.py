#!/usr/bin/env python
with open('main.py', 'r') as f:
    try:
        compile(f.read(), 'main.py', 'exec')
        print("OK")
    except SyntaxError as e:
        print(f"Error line {e.lineno}")
