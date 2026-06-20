#!/usr/bin/env python3
"""
Setup default users for the system using hashlib (no bcrypt dependency issues)
"""

import sqlite3
import hashlib

conn = sqlite3.connect("ngo.db")
cur = conn.cursor()

# Define users to add/update
users = [
    {
        "username": "admin",
        "password": "admin123",
        "role": "admin",
        "email": "admin@uromi.org"
    },
    {
        "username": "finance",
        "password": "Finance@2024",
        "role": "finance",
        "email": "finance@uromi.org"
    },
    {
        "username": "audit",
        "password": "Audit@2024",
        "role": "audit",
        "email": "audit@uromi.org"
    }
]

def hash_password(password: str) -> str:
    """Hash password using SHA256"""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

print("Setting up default users...")
for user in users:
    hashed_pwd = hash_password(user["password"])
    
    try:
        # Check if user exists
        cur.execute("SELECT id FROM users WHERE username = ?", (user["username"],))
        existing = cur.fetchone()
        
        if existing:
            # Update existing user
            cur.execute("""
            UPDATE users SET password = ?, role = ?, email = ?, is_active = 1
            WHERE username = ?
            """, (hashed_pwd, user["role"], user["email"], user["username"]))
            print(f"✓ {user['role'].upper()}: {user['username']} / {user['password']} (updated)")
        else:
            # Insert new user
            cur.execute("""
            INSERT INTO users (username, password, role, email, is_active)
            VALUES (?, ?, ?, ?, 1)
            """, (user["username"], hashed_pwd, user["role"], user["email"]))
            print(f"✓ {user['role'].upper()}: {user['username']} / {user['password']} (created)")
    except Exception as e:
        print(f"✗ {user['role'].upper()}: Error - {e}")

conn.commit()

# Display all users
print("\n📋 All users in database:")
cur.execute("SELECT username, role, email, is_active FROM users ORDER BY role DESC")
for username, role, email, is_active in cur.fetchall():
    status = "✓ Active" if is_active else "✗ Inactive"
    print(f"  • {username:15} | {role:10} | {email:25} | {status}")

conn.close()
print("\n✓ Default users setup complete!")
