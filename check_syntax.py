import ast
import sys

try:
    with open('main.py', 'r') as f:
        ast.parse(f.read())
    print('✓ Syntax is valid')
    sys.exit(0)
except SyntaxError as e:
    print(f'✗ Syntax Error at line {e.lineno}: {e.msg}')
    print(f'  Text: {e.text}')
    if e.offset:
        print(f'  {" " * (e.offset - 1)}^')
    sys.exit(1)
