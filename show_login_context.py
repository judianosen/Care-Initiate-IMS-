from pathlib import Path
text = Path('main.py').read_text(encoding='utf-8', errors='replace')
lines = text.splitlines()
for i in range(1510, 1535):
    print(i+1, lines[i])
