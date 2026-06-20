from pathlib import Path
text = Path('main.py').read_text(encoding='utf-8', errors='replace')
for i, line in enumerate(text.splitlines(), start=1):
    if 'login_page' in line or 'login_user' in line or ('def' in line and 'login' in line):
        print(i, line)
