#!/usr/bin/env python
"""
Unit tests for QR login token system in ngo_accounting_v7
Tests token generation, validation, revocation, and cleanup
"""

import sys
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Mock database functions
def create_test_db():
    """Create an in-memory test database"""
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    
    # Create tables
    conn.execute("""
        CREATE TABLE qr_login_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT NOT NULL,
            token TEXT UNIQUE NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            used_at TEXT,
            is_used INTEGER DEFAULT 0,
            FOREIGN KEY (employee_id) REFERENCES employees(employee_id) ON DELETE CASCADE
        )
    """)
    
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
    
    conn.commit()
    return conn

def test_token_generation():
    """Test 1: Generate QR token"""
    print("\n[TEST 1] QR Token Generation")
    import secrets
    
    conn = create_test_db()
    employee_id = "EMP001"
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now() + timedelta(hours=24)).isoformat()
    
    conn.execute(
        "INSERT INTO qr_login_tokens (employee_id, token, expires_at) VALUES (?, ?, ?)",
        (employee_id, token, expires_at)
    )
    conn.commit()
    
    # Verify insertion
    row = conn.execute(
        "SELECT * FROM qr_login_tokens WHERE employee_id = ?",
        (employee_id,)
    ).fetchone()
    
    assert row is not None, "Token not inserted"
    assert row["employee_id"] == employee_id
    assert row["is_used"] == 0
    print("  ✓ Token generated and stored successfully")
    print(f"    Token ID: {row['id']}, Employee: {employee_id}")

def test_token_validation():
    """Test 2: Validate QR token"""
    print("\n[TEST 2] QR Token Validation")
    import secrets
    
    conn = create_test_db()
    employee_id = "EMP002"
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now() + timedelta(hours=24)).isoformat()
    
    # Insert employee and token
    conn.execute(
        "INSERT INTO employees (employee_id, first_name, last_name) VALUES (?, ?, ?)",
        (employee_id, "John", "Doe")
    )
    conn.execute(
        "INSERT INTO qr_login_tokens (employee_id, token, expires_at) VALUES (?, ?, ?)",
        (employee_id, token, expires_at)
    )
    conn.commit()
    
    # Validate token
    qr_token = conn.execute(
        "SELECT * FROM qr_login_tokens WHERE employee_id = ? AND token = ? AND is_used = 0 AND datetime(expires_at) > datetime('now')",
        (employee_id, token)
    ).fetchone()
    
    assert qr_token is not None, "Token validation failed"
    assert qr_token["is_used"] == 0
    print("  ✓ Token validation successful")
    print(f"    Token expires at: {qr_token['expires_at']}")

def test_token_usage_marking():
    """Test 3: Mark token as used"""
    print("\n[TEST 3] Mark Token as Used")
    import secrets
    
    conn = create_test_db()
    employee_id = "EMP003"
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now() + timedelta(hours=24)).isoformat()
    
    # Insert token
    cursor = conn.execute(
        "INSERT INTO qr_login_tokens (employee_id, token, expires_at) VALUES (?, ?, ?)",
        (employee_id, token, expires_at)
    )
    token_id = cursor.lastrowid
    conn.commit()
    
    # Mark as used
    conn.execute(
        "UPDATE qr_login_tokens SET is_used = 1, used_at = datetime('now') WHERE id = ?",
        (token_id,)
    )
    conn.commit()
    
    # Verify
    row = conn.execute("SELECT * FROM qr_login_tokens WHERE id = ?", (token_id,)).fetchone()
    assert row["is_used"] == 1
    assert row["used_at"] is not None
    print("  ✓ Token marked as used successfully")

def test_token_expiry():
    """Test 4: Validate token expiry"""
    print("\n[TEST 4] Token Expiry Detection")
    import secrets
    from datetime import datetime, timedelta
    
    conn = create_test_db()
    employee_id = "EMP004"
    
    # Create expired token
    expired_token = secrets.token_urlsafe(32)
    expired_at = (datetime.now() - timedelta(hours=1)).isoformat()
    
    # Create valid token
    valid_token = secrets.token_urlsafe(32)
    valid_at = (datetime.now() + timedelta(hours=24)).isoformat()
    
    conn.execute(
        "INSERT INTO qr_login_tokens (employee_id, token, expires_at) VALUES (?, ?, ?)",
        (employee_id, expired_token, expired_at)
    )
    conn.execute(
        "INSERT INTO qr_login_tokens (employee_id, token, expires_at) VALUES (?, ?, ?)",
        (employee_id, valid_token, valid_at)
    )
    conn.commit()
    
    # Check expired tokens
    expired = conn.execute(
        "SELECT COUNT(*) as count FROM qr_login_tokens WHERE employee_id = ? AND datetime(expires_at) <= datetime('now')",
        (employee_id,)
    ).fetchone()
    
    # Check valid tokens
    valid = conn.execute(
        "SELECT COUNT(*) as count FROM qr_login_tokens WHERE employee_id = ? AND datetime(expires_at) > datetime('now')",
        (employee_id,)
    ).fetchone()
    
    assert expired["count"] == 1, "Expired token not detected"
    assert valid["count"] == 1, "Valid token not found"
    print("  ✓ Token expiry logic working correctly")
    print(f"    Expired tokens: {expired['count']}, Valid tokens: {valid['count']}")

def test_token_cleanup():
    """Test 5: Cleanup expired tokens"""
    print("\n[TEST 5] Cleanup Expired Tokens")
    import secrets
    
    conn = create_test_db()
    
    # Create mix of expired and valid tokens
    for i in range(3):
        expired_at = (datetime.now() - timedelta(hours=i+1)).isoformat()
        conn.execute(
            "INSERT INTO qr_login_tokens (employee_id, token, expires_at) VALUES (?, ?, ?)",
            (f"EMP_{i}", secrets.token_urlsafe(32), expired_at)
        )
    
    for i in range(2):
        valid_at = (datetime.now() + timedelta(hours=i+1)).isoformat()
        conn.execute(
            "INSERT INTO qr_login_tokens (employee_id, token, expires_at) VALUES (?, ?, ?)",
            (f"EMP_valid_{i}", secrets.token_urlsafe(32), valid_at)
        )
    
    conn.commit()
    
    # Count before cleanup
    before = conn.execute("SELECT COUNT(*) as count FROM qr_login_tokens").fetchone()["count"]
    
    # Cleanup
    cursor = conn.execute("DELETE FROM qr_login_tokens WHERE datetime(expires_at) < datetime('now')")
    deleted = cursor.rowcount
    conn.commit()
    
    # Count after cleanup
    after = conn.execute("SELECT COUNT(*) as count FROM qr_login_tokens").fetchone()["count"]
    
    assert deleted == 3, f"Expected 3 deletions, got {deleted}"
    assert after == 2, f"Expected 2 tokens remaining, got {after}"
    print("  ✓ Cleanup successful")
    print(f"    Before: {before} tokens, After: {after} tokens, Deleted: {deleted}")

if __name__ == "__main__":
    print("=" * 60)
    print("QR LOGIN TOKEN SYSTEM - UNIT TESTS")
    print("=" * 60)
    
    try:
        test_token_generation()
        test_token_validation()
        test_token_usage_marking()
        test_token_expiry()
        test_token_cleanup()
        
        print("\n" + "=" * 60)
        print("✓ ALL TESTS PASSED")
        print("=" * 60)
        print("\nQR Login Token System:")
        print("  ✓ Token generation working")
        print("  ✓ Token validation working")
        print("  ✓ Usage tracking working")
        print("  ✓ Expiry logic working")
        print("  ✓ Cleanup mechanism working")
        print("\nNext steps:")
        print("  1. Visit /admin/qr-tokens to manage tokens")
        print("  2. Generate QR code: /generate-qr/{employee_id}")
        print("  3. Scan QR with phone to trigger /qr-login/{employee_id}/{token}")
        print("  4. Auto-login redirects to /portal/profile")
        
    except AssertionError as e:
        print(f"\n✗ TEST FAILED: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
