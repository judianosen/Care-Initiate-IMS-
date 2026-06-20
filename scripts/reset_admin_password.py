from database import SessionLocal
import models

def reset_password(admin_id: int, new_password: str):
    db = SessionLocal()

    try:
        admin = db.query(models.Admin).filter(models.Admin.id == admin_id).first()

        if not admin:
            print("Admin not found")
            return

        admin.password = new_password
        db.commit()

        print("Password updated successfully")

    except Exception as e:
        db.rollback()
        print("Error:", e)

    finally:
        db.close()

if __name__ == "__main__":
    reset_password(1, "new_secure_password")
import sqlite3
from pathlib import Path
import secrets
import hashlib
import sys

DB = Path(__file__).resolve().parent.parent / 'ngo.db'
if not DB.exists():
    print('DB_NOT_FOUND', DB)
    raise SystemExit(1)

username = sys.argv[1] if len(sys.argv) > 1 else 'admin'

# generate a reasonably strong temporary password
temp_password = secrets.token_urlsafe(8)
# use SHA256 hex digest for compatibility with the app verify fallback
hashed = hashlib.sha256(temp_password.encode('utf-8')).hexdigest()

conn = sqlite3.connect(str(DB))
conn.row_factory = sqlite3.Row
cur = conn.cursor()

row = cur.execute('SELECT id, username, email FROM users WHERE username = ?', (username,)).fetchone()
if not row:
    print('NO_USER_FOUND', username)
    conn.close()
    raise SystemExit(1)

cur.execute('UPDATE users SET password = ?, is_active = 1 WHERE id = ?', (hashed, row['id']))
conn.commit()

print('UPDATED')
print('username:', row['username'])
print('email:', row['email'])
print('temporary_password:', temp_password)
print('db_id:', row['id'])

conn.close()
