import bcrypt

# The hashed password from the database
hashed = "$2b$12$VsrEh7VaWQcA51u4s4UUHu7f7hlDT/Xb0GdB9TZRkuP41gmsIfhym"

# Common passwords to try
common_passwords = ["admin", "password", "admin123", "password123", "123456", "admin123", "test123"]

for password in common_passwords:
    if bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8')):
        print(f"Password found: {password}")
        break
else:
    print("Password not found in common list")