from pathlib import Path
text = Path('main.py').read_text(encoding='utf-8', errors='replace')
lines = text.splitlines()
for i, l in enumerate(lines, 1):
    if '@app.post("/login")' in l or "@app.post('/login')" in l or '@app.get("/login")' in l or "@app.get('/login')" in l:
        print(i, l)
