import sqlite3
import random
import string
from pathlib import Path

DB_FILE = Path("ngo.db")

conn = sqlite3.connect(str(DB_FILE))
cur = conn.cursor()

# GET ALL EMPLOYEES
cur.execute("""
SELECT id, full_name, email
FROM employees
""")

employees = cur.fetchall()

print(f"Found {len(employees)} employees. Processing...\n")

count = 0
for emp in employees:

    employee_id = emp[0]
    full_name = emp[1]
    email = emp[2]

    # CHECK IF ACCOUNT ALREADY EXISTS
    cur.execute("""
    SELECT id
    FROM users
    WHERE employee_id=?
    """, (employee_id,))

    existing = cur.fetchone()

    if existing:
        print(f"Skipping {full_name} - account already exists")
        continue

    # AUTO USERNAME
    if email:
        username = email.split("@")[0].lower()
    else:
        username = full_name.lower().replace(" ", "")

    # AUTO PASSWORD
    password = ''.join(random.choices(
        string.ascii_uppercase + string.digits,
        k=8
    ))

    # CREATE USER ACCOUNT
    try:
        cur.execute("""
        INSERT INTO users (
            employee_id,
            username,
            password
        )
        VALUES (?, ?, ?)
        """, (
            employee_id,
            username,
            password
        ))
        count += 1
        print(f"""
Employee: {full_name}
Username: {username}
Password: {password}
""")
    except Exception as e:
        print(f"Error creating account for {full_name}: {e}")

conn.commit()
conn.close()

print(f"\n{count} new employee accounts created successfully.")
