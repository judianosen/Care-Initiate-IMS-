from database import SessionLocal
import models

def list_admins():
    db = SessionLocal()

    try:
        admins = db.query(models.Admin).all()

        print("\n=== ADMIN LIST ===")
        for a in admins:
            print(f"{a.id} | {a.name} | {a.email}")

    finally:
        db.close()

if __name__ == "__main__":
    list_admins()
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / 'ngo.db'
if not DB.exists():
    print('DB_NOT_FOUND', DB)
    raise SystemExit(1)

conn = sqlite3.connect(str(DB))
conn.row_factory = sqlite3.Row
cur = conn.cursor()

print('DB_FILE:', DB)
print('\nAdmin-role users (role EXACT or containing admin):')
for row in cur.execute("SELECT id, username, email, role, is_active FROM users WHERE LOWER(role) LIKE '%admin%'"):
    print(dict(row))

print('\nAll users:')
for row in cur.execute('SELECT id, username, email, role, is_active FROM users'):
    print(dict(row))

conn.close()
