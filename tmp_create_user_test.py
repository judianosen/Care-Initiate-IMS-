from starlette.testclient import TestClient
import sqlite3
import main

# Ensure an admin user exists for the test
with main.get_db() as conn:
    conn.execute(
        "INSERT OR IGNORE INTO users (username, password, email, role, is_active) VALUES (?, ?, ?, ?, 1)",
        ("admin", main.hash_password("AdminPass123!"), "admin@example.com", "admin")
    )
    conn.commit()

client = TestClient(main.app)

# Log in as admin
response = client.post("/login", data={"username": "admin", "password": "AdminPass123!", "role": "admin"})
print("login status", response.status_code)
print("login headers", response.headers.get('location'))

# Try to create a new user
response = client.post("/admin/create-user", data={
    "username": "newuser",
    "password": "NewUserPass123!",
    "role": "finance",
    "email": "newuser@example.com"
})
print("create status", response.status_code)
print("create headers", response.headers.get('location'))
print(response.text)
