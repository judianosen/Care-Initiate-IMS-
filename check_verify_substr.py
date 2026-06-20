from pathlib import Path
text = Path('main.py').read_text(encoding='utf-8', errors='replace')
print('found', 'verify_password' in text)
print('index', text.find('verify_password'))
print('first64', text[text.find('verify_password')-32:text.find('verify_password')+64] if 'verify_password' in text else 'none')
