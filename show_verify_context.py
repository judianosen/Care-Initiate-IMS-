from pathlib import Path
text = Path('main.py').read_text(encoding='utf-8', errors='replace')
lines = text.splitlines()
for i, line in enumerate(lines, start=1):
    if 'def verify_password' in line:
        for j in range(max(1, i-3), min(len(lines), i+10)):
            print(j, lines[j-1])
        break
