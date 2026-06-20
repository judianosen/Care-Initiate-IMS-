import pathlib
p = pathlib.Path('main.py')
text = p.read_text(encoding='utf-8', errors='backslashreplace')
lines = text.splitlines()
for i in range(1450, 1515):
    print(f'{i+1}: {lines[i]!r}')
