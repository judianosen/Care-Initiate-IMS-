from pathlib import Path
text = Path('main.py').read_text()
for i, line in enumerate(text.splitlines(), start=1):
    if 'login_page' in line or 'login_user' in line or 'def login' in line or 'login' in line and 'def' in line:
        print(i, line)
