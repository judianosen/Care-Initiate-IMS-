from pathlib import Path
root = Path('c:/Users/Administrator/Desktop/ngo_accounting_v7')
for p in root.rglob('*.py'):
    text = p.read_text(encoding='utf-8', errors='ignore')
    if 'include_router' in text or 'APIRouter' in text or 'router =' in text or 'router.' in text:
        if 'login' in text or 'router.post("/login"' in text or 'router.get("/login"' in text:
            print(p)
            for i,line in enumerate(text.splitlines(), 1):
                if 'login' in line or 'include_router' in line or 'APIRouter' in line or 'router =' in line:
                    print(i, line)
            print('---')
