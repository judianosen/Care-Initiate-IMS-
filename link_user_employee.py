import sqlite3

conn = sqlite3.connect('ngo.db')
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# First, let's see what users exist
print("=== Current Users ===")
users = cursor.execute("SELECT id, username, role, employee_id FROM users").fetchall()
for user in users:
    print(f"  ID: {user['id']}, Username: {user['username']}, Role: {user['role']}, Employee ID: {user['employee_id']}")

print("\n=== Employees ===")
employees = cursor.execute("SELECT id, employee_id, full_name FROM employees WHERE is_active = 1").fetchall()
for emp in employees:
    print(f"  DB ID: {emp['id']}, Employee ID: {emp['employee_id']}, Name: {emp['full_name']}")

# Link admin user to first employee
print("\n=== Linking User to Employee ===")
admin_user = cursor.execute("SELECT id FROM users WHERE username = 'admin' LIMIT 1").fetchone()
first_employee = cursor.execute("SELECT employee_id FROM employees WHERE is_active = 1 LIMIT 1").fetchone()

if admin_user and first_employee:
    cursor.execute(
        "UPDATE users SET employee_id = ? WHERE id = ?",
        (first_employee['employee_id'], admin_user['id'])
    )
    conn.commit()
    print(f"✓ Linked admin user to employee {first_employee['employee_id']}")
else:
    print("✗ Could not find admin user or employee to link")

conn.close()