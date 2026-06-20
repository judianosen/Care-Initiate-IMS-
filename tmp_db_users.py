import main

with main.get_db() as conn:
    rows = conn.execute("SELECT id, username, password, role, is_active FROM users ORDER BY id DESC LIMIT 5").fetchall()
    for row in rows:
        print(dict(row))
