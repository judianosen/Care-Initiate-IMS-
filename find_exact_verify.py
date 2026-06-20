from pathlib import Path
text = Path('main.py').read_text(encoding='utf-8', errors='replace')
for i, line in enumerate(text.splitlines(), 1):
    if 'def verify_password' in line:
        print(i, line)
        break
else:
    print('not found')
