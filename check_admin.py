import sqlite3

conn = sqlite3.connect('ngo.db')
c = conn.cursor()

# Check admin users
c.execute('SELECT username, role, password FROM users WHERE role="admin" OR username LIKE "%admin%"')
results = c.fetchall()
print('Admin users:')
for row in results:
    print(f'Username: {row[0]}, Role: {row[1]}, Password: {row[2]}')

# Also check all users to see what's available
c.execute('SELECT username, role FROM users')
all_users = c.fetchall()
print('\nAll users:')
for row in all_users:
    print(f'Username: {row[0]}, Role: {row[1]}')

conn.close()