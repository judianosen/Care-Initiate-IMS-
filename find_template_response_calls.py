import ast
from pathlib import Path

for path in [Path('main.py'), Path('api.py')]:
    text = path.read_text(encoding='utf-8', errors='replace')
    tree = ast.parse(text)
    print('FILE:', path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == 'TemplateResponse':
                if node.args:
                    first = node.args[0]
                    if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
                        print('  Line', node.lineno, 'first arg type', type(first).__name__, ast.dump(first, include_attributes=False))
                else:
                    print('  Line', node.lineno, 'no args')
