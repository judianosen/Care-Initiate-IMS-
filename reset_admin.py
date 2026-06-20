import sqlite3
import bcrypt

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

# Connect to database
conn = sqlite3.connect('ngo.db')
c = conn.cursor()

# Update admin password to 'admin123'
new_password = 'admin123'
hashed_password = hash_password(new_password)

c.execute('UPDATE users SET password = ?, role = ? WHERE username = ?', (hashed_password, 'admin', 'admin'))
conn.commit()

print(f"Admin password updated to: {new_password}")
print("Username: admin")
print("Role: admin")

conn.close()