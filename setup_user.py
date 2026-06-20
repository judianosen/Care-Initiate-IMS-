#!/usr/bin/env python
import os
import psycopg2
import bcrypt

# Connect to PostgreSQL
url = os.getenv('DIRECT_URL', 'postgresql://postgres.qlwpckqzsispkjmcjzyj:TempPass2026ABC@aws-0-eu-west-1.pooler.supabase.com:5432/postgres')
conn = psycopg2.connect(url)
cur = conn.cursor()

# Hash the password
password = 'Test1234'
hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

# Get first employee
cur.execute('SELECT employee_id FROM employees LIMIT 1')
emp_row = cur.fetchone()

if emp_row:
    employee_id = emp_row[0]
    # Insert or update user
    cur.execute('''
        INSERT INTO users (employee_id, username, password, email, role, is_active)
        VALUES (%s, %s, %s, %s, %s, 1)
        ON CONFLICT (username) DO UPDATE SET password=%s, email=%s, role=%s
    ''', (employee_id, 'johnmanager', hashed, 'john@ngo.test', 'admin', hashed, 'john@ngo.test', 'admin'))
    conn.commit()
    print("✓ User created: johnmanager / Test1234")
    print("✓ Role: admin")
else:
    print("✗ No employees found in database")

cur.close()
conn.close()
