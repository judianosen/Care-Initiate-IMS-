import os
import sqlite3
import secrets
import tempfile
from datetime import datetime, timedelta
from fastapi.testclient import TestClient

import main


def make_temp_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE employees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT UNIQUE NOT NULL,
            first_name TEXT,
            last_name TEXT,
            email TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            email TEXT,
            role TEXT DEFAULT 'staff',
            is_active INTEGER DEFAULT 1,
            employee_id TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE qr_login_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT NOT NULL,
            token TEXT UNIQUE NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            used_at TEXT,
            is_used INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()
    return path


def get_db_for_path(path):
    def open_db():
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn
    return open_db


def test_qr_login_redirect_to_employee_portal():
    """Ensure valid QR login redirects employees to /employee-portal."""
    db_path = make_temp_db()
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        employee_id = "TEST-QR-001"
        token = secrets.token_urlsafe(32)
        expires_at = (datetime.now() + timedelta(hours=24)).isoformat()

        conn.execute(
            "INSERT INTO employees (employee_id, first_name, last_name, email) VALUES (?, ?, ?, ?)",
            (employee_id, "Test", "Employee", "test@example.com")
        )
        conn.execute(
            "INSERT INTO users (username, password, email, role, employee_id) VALUES (?, ?, ?, ?, ?)",
            ("testuser", "password", "test@example.com", "staff", employee_id)
        )
        conn.execute(
            "INSERT INTO qr_login_tokens (employee_id, token, expires_at) VALUES (?, ?, ?)",
            (employee_id, token, expires_at)
        )
        conn.commit()
        conn.close()

        main.init_db = lambda: None
        main.get_db = get_db_for_path(db_path)
        with TestClient(main.app) as client:
            response = client.get(f"/qr-login/{employee_id}/{token}", follow_redirects=False)

            assert response.status_code == 303, f"Expected redirect, got {response.status_code}"
            assert response.headers["location"] == "/employee-portal"
    finally:
        try:
            os.remove(db_path)
        except PermissionError:
            pass


if __name__ == "__main__":
    test_qr_login_redirect_to_employee_portal()
    print("✓ QR login redirect test passed")
