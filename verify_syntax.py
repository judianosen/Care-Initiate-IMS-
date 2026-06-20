
import ast
import sys

try:
    with open('main.py', 'r', encoding='utf-8') as f:
        source_code = f.read()
    ast.parse(source_code)
    print("✅ Syntax is valid!")
    sys.exit(0)
except SyntaxError as e:
    print(f"❌ Syntax Error at line {e.lineno}: {e.msg}")
    print(f"   Text: {e.text}")
    sys.exit(1)
except Exception as e:
    print(f"❌ Error: {type(e).__name__}: {e}")
    sys.exit(1)
