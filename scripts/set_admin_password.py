"""Utility: set or update the `admin` user's password hash in the DB.

Usage:
  python scripts/set_admin_password.py --password Admin_test
  python scripts/set_admin_password.py --hash <hex-or-bcrypt-hash>

By default the script will set the password to the SHA256 hash of the provided
plaintext. If you pass a hash explicitly via `--hash` the script will store it
as-is.
"""
import argparse
import hashlib
import sys
from db_postgres import get_db


def sha256_hash(pw: str) -> str:
    return hashlib.sha256(pw.encode('utf-8')).hexdigest()


def set_admin_password(password_hash: str):
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                # Check if admin user exists
                cur.execute("SELECT id FROM users WHERE username = %s", ('admin',))
                row = cur.fetchone()
                if row:
                    cur.execute(
                        "UPDATE users SET password = %s, email = %s, role = %s, is_active = %s WHERE username = %s",
                        (password_hash, 'admin@ngo.test', 'admin', 1, 'admin')
                    )
                else:
                    cur.execute(
                        "INSERT INTO users (employee_id, username, password, email, role, is_active) VALUES (%s, %s, %s, %s, %s, %s)",
                        (None, 'admin', password_hash, 'admin@ngo.test', 'admin', 1)
                    )
            conn.commit()
        print('[OK] admin user set/updated successfully')
    except Exception as e:
        print('[ERROR] Failed to set admin password:', e)
        sys.exit(2)


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--password', '-p', help='Plaintext password to hash and store')
    group.add_argument('--hash', '-H', help='Password hash to store as-is (hex or bcrypt)')
    args = parser.parse_args()

    if args.password:
        h = sha256_hash(args.password)
    else:
        h = args.hash

    set_admin_password(h)


if __name__ == '__main__':
    main()
