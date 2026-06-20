from pathlib import Path
text = Path('main.py').read_text(encoding='utf-8', errors='replace')
for i, l in enumerate(text.splitlines(), 1):
    if '/login' in l:
        print(i, l)
