import os
import psycopg2
import bcrypt
import sys

try:
    url = os.getenv('DIRECT_URL', 'postgresql://postgres.qlwpckqzsispkjmcjzyj:TempPass2026ABC@aws-0-eu-west-1.pooler.supabase.com:5432/postgres')
    conn = psycopg2.connect(url)
    cur = conn.cursor()
    
    # Check existing users
    cur.execute('SELECT COUNT(*) as cnt FROM users')
    user_count = cur.fetchone()[0]
    print(f"Current user count: {user_count}")
    
    if user_count == 0:
        print("No users found. Creating test user...")
        
        # Get first employee
        cur.execute('SELECT employee_id FROM employees LIMIT 1')
        emp_row = cur.fetchone()
        
        if emp_row:
            employee_id = emp_row[0]
            password = 'Test1234'
            hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
            
            cur.execute('''
                INSERT INTO users (employee_id, username, password, email, role, is_active)
                VALUES (%s, %s, %s, %s, %s, 1)
            ''', (employee_id, 'johnmanager', hashed, 'john@ngo.test', 'admin'))
            
            conn.commit()
            print("\nSUCCESS! Login with:")
            print("  Username: johnmanager")
            print("  Password: Test1234")
        else:
            print("ERROR: No employees found in database")
    else:
        print("Users already exist in database")
        cur.execute('SELECT username, role FROM users LIMIT 5')
        for row in cur.fetchall():
            print(f"  - {row[0]} ({row[1]})")
    
    cur.close()
    conn.close()
    
except Exception as e:
    print(f"ERROR: {e}")
    sys.exit(1)
