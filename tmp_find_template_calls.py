import ast
from pathlib import Path

source = Path('main.py').read_text(encoding='utf-8')
module = ast.parse(source)

class Visitor(ast.NodeVisitor):
    def visit_Call(self, node):
        func = node.func
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == 'templates' and func.attr == 'TemplateResponse':
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                print('Line', node.lineno, 'first arg string:', node.args[0].value)
        self.generic_visit(node)

Visitor().visit(module)
