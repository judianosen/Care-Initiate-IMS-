import sqlite3

conn = sqlite3.connect('ngo.db')
cursor = conn.cursor()

# Check database integrity
result = conn.execute('PRAGMA integrity_check').fetchone()
print('Database integrity check:', result)

# Check if timesheets table exists
cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='timesheets';")
timesheets_exists = len(cursor.fetchall()) > 0
print(f"Timesheets table exists: {timesheets_exists}")

# Check users table columns
cursor.execute("PRAGMA table_info(users);")
users_columns = [col[1] for col in cursor.fetchall()]
print(f"Users table columns: {users_columns}")
print(f"employee_id column exists: {'employee_id' in users_columns}")

# Check employees table columns
cursor.execute("PRAGMA table_info(employees);")
employees_columns = [col[1] for col in cursor.fetchall()]
print(f"Employees table columns: {employees_columns}")

conn.close()