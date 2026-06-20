"""
Scan Python files and fix calls to `templates.TemplateResponse` that pass a dict
as the first positional argument (common mistake). Swap the args so the
template name string is first and the context dict second.

Usage:
    python scripts/fix_template_calls.py

This script makes minimal, conservative edits and prints files modified.
It only swaps positional args when the first arg is a dict literal and the
second arg is a string literal.
"""
import ast
import io
import os
import sys

class TemplateCallFixer(ast.NodeTransformer):
    def __init__(self):
        self.modified = False

    def visit_Call(self, node):
        # Look for calls like templates.TemplateResponse(...)
        try:
            if isinstance(node.func, ast.Attribute) and node.func.attr == 'TemplateResponse':
                # If positional args present and first is a Dict literal and second is a Str/Constant string
                if len(node.args) >= 2 and isinstance(node.args[0], ast.Dict) and (
                    isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str)
                    or isinstance(node.args[1], ast.Str)
                ):
                    # swap
                    node.args[0], node.args[1] = node.args[1], node.args[0]
                    self.modified = True
        except Exception:
            pass
        return self.generic_visit(node)


def fix_file(path):
    with open(path, 'r', encoding='utf-8') as f:
        src = f.read()
    try:
        tree = ast.parse(src, filename=path)
    except Exception as e:
        print(f"Skipping {path}: parse error: {e}")
        return False
    fixer = TemplateCallFixer()
    new_tree = fixer.visit(tree)
    if not fixer.modified:
        return False
    # Unparse AST back to source
    try:
        import astor
        new_src = astor.to_source(new_tree)
    except Exception:
        try:
            # Python 3.9+ has ast.unparse
            new_src = ast.unparse(new_tree)
        except Exception as e:
            print(f"Cannot unparse {path}: {e}")
            return False
    # Write back
    with open(path, 'w', encoding='utf-8') as f:
        f.write(new_src)
    return True


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    py_files = []
    for dirpath, dirnames, filenames in os.walk(root):
        # skip venv
        if '.venv' in dirpath or 'venv' in dirpath:
            continue
        for fn in filenames:
            if fn.endswith('.py'):
                py_files.append(os.path.join(dirpath, fn))
    modified_files = []
    for p in py_files:
        if fix_file(p):
            modified_files.append(p)
    if modified_files:
        print('Modified files:')
        for p in modified_files:
            print(' -', p)
    else:
        print('No changes made.')

if __name__ == '__main__':
    main()
