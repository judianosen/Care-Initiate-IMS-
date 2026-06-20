from pathlib import Path
text = Path('main.py').read_text(encoding='utf-8', errors='replace')
lines = text.splitlines()
for i in range(132, 145):
    print(i+1, repr(lines[i]))
