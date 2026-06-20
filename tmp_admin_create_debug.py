from starlette.testclient import TestClient
import main

with main.get_db() as conn:
    conn.execute(
        "INSERT OR IGNORE INTO users (username, password, email, role, is_active) VALUES (?, ?, ?, ?, 1)",
        ("admin", main.hash_password("AdminPass123!"), "admin@example.com", "admin")
    )
    conn.commit()

client = TestClient(main.app)
response = client.post("/login", data={"username": "admin", "password": "AdminPass123!", "role": "admin"})
print("login status", response.status_code)
print("login url", response.url)
print("login history", [r.status_code for r in response.history])
print("login cookies", client.cookies)
print("login text snippet", response.text[:400])

response = client.post("/admin/create-user", data={
    "username": "newuser2",
    "password": "NewUserPass123!",
    "role": "finance",
    "email": "newuser2@example.com"
})
print("create status", response.status_code)
print("create url", response.url)
print("create history", [r.status_code for r in response.history])
print("create text snippet", response.text[:400])
