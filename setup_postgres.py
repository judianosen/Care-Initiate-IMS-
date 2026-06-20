#!/usr/bin/env python3
"""
PostgreSQL Setup Script

This script helps set up PostgreSQL database and user for the NGO Accounting system.
Run this before migrating data from SQLite.

Requirements:
- PostgreSQL server running
- psql command available
- Admin access to PostgreSQL

Usage:
1. Install PostgreSQL and start the service
2. Run: python setup_postgres.py
3. Follow the prompts
"""

import os
import sys
import subprocess
import getpass
from pathlib import Path

def run_psql_command(command, dbname=None, user=None, password=None):
    """Run a psql command"""
    cmd = ['psql']

    if dbname:
        cmd.extend(['-d', dbname])
    if user:
        cmd.extend(['-U', user])

    env = os.environ.copy()
    if password:
        env['PGPASSWORD'] = password

    try:
        result = subprocess.run(
            cmd,
            input=command,
            text=True,
            capture_output=True,
            env=env
        )
        return result.returncode == 0, result.stdout, result.stderr
    except FileNotFoundError:
        print("ERROR: psql command not found. Please install PostgreSQL client tools.")
        return False, "", "psql not found"

def main():
    """Main setup function"""
    print("PostgreSQL Setup for NGO Accounting System")
    print("=" * 50)

    # Check if psql is available
    success, _, _ = run_psql_command("\\q")
    if not success:
        print("ERROR: Cannot connect to PostgreSQL. Please ensure:")
        print("1. PostgreSQL server is running")
        print("2. You have psql client installed")
        print("3. You can connect to PostgreSQL (try: psql -U postgres)")
        return 1

    print("✓ PostgreSQL connection successful")

    # Get PostgreSQL admin credentials
    print("\nEnter PostgreSQL admin credentials:")
    admin_user = input("Admin username [postgres]: ").strip() or "postgres"
    admin_password = getpass.getpass("Admin password: ")

    # Test admin connection
    success, _, error = run_psql_command("\\q", user=admin_user, password=admin_password)
    if not success:
        print(f"ERROR: Cannot connect as admin: {error}")
        return 1

    print("✓ Admin connection successful")

    # Get database details
    print("\nDatabase Configuration:")
    db_name = input("Database name [ngo_accounting]: ").strip() or "ngo_accounting"
    db_user = input("Application username [ngo_user]: ").strip() or "ngo_user"
    db_password = getpass.getpass("Application password: ")

    # Create database
    print(f"\nCreating database '{db_name}'...")
    create_db_sql = f"CREATE DATABASE {db_name};"
    success, output, error = run_psql_command(
        create_db_sql,
        user=admin_user,
        password=admin_password
    )

    if not success and "already exists" not in error.lower():
        print(f"ERROR creating database: {error}")
        return 1
    elif "already exists" in error.lower():
        print(f"✓ Database '{db_name}' already exists")
    else:
        print(f"✓ Database '{db_name}' created")

    # Create user
    print(f"Creating user '{db_user}'...")
    create_user_sql = f"CREATE USER {db_user} WITH PASSWORD '{db_password}';"
    success, output, error = run_psql_command(
        create_user_sql,
        user=admin_user,
        password=admin_password
    )

    if not success and "already exists" not in error.lower():
        print(f"ERROR creating user: {error}")
        return 1
    elif "already exists" in error.lower():
        print(f"✓ User '{db_user}' already exists")
        # Update password
        alter_user_sql = f"ALTER USER {db_user} PASSWORD '{db_password}';"
        run_psql_command(alter_user_sql, user=admin_user, password=admin_password)
        print(f"✓ User '{db_user}' password updated")
    else:
        print(f"✓ User '{db_user}' created")

    # Grant permissions
    print("Granting permissions...")
    grant_sql = f"""
    GRANT ALL PRIVILEGES ON DATABASE {db_name} TO {db_user};
    \\c {db_name}
    GRANT ALL ON SCHEMA public TO {db_user};
    GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO {db_user};
    GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO {db_user};
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO {db_user};
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO {db_user};
    """

    success, output, error = run_psql_command(
        grant_sql,
        user=admin_user,
        password=admin_password
    )

    if not success:
        print(f"WARNING: Some permissions may not have been granted: {error}")
    else:
        print("✓ Permissions granted")

    # Update .env file
    env_file = Path(__file__).resolve().parent / ".env"
    env_content = f"""# Database Configuration
DATABASE_URL=postgresql://{db_user}:{db_password}@localhost:5432/{db_name}

# For development, you can use SQLite as fallback
USE_SQLITE=false

# PostgreSQL Connection Details
DB_HOST=localhost
DB_PORT=5432
DB_NAME={db_name}
DB_USER={db_user}
DB_PASSWORD={db_password}
"""

    try:
        with open(env_file, 'w') as f:
            f.write(env_content)
        print(f"✓ Updated .env file with database configuration")
    except Exception as e:
        print(f"ERROR updating .env file: {e}")
        print("Please manually update your .env file with:")
        print(env_content)

    print("\n" + "=" * 50)
    print("PostgreSQL setup completed successfully!")
    print("\nNext steps:")
    print("1. Run the migration script: python migrate_to_postgres.py")
    print("2. Start the application: python main.py")
    print("3. Test that everything works with PostgreSQL")

    return 0

if __name__ == "__main__":
    sys.exit(main())