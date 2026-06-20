import bcrypt

# Test the new admin password
hashed = "$2b$12$WlZ7Z0Wf1z8Rhu1sBzIZ.uVx0TxO9EgMcXdw96ZzOOGUT37Pwoao2"
password = "admin123"

result = bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))
print(f"Password 'admin123' verification: {result}")