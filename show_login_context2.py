from pathlib import Path
text = Path('main.py').read_text(encoding='utf-8', errors='replace')
lines = text.splitlines()
for i in range(1518, 1568):
    print(i+1, lines[i])
