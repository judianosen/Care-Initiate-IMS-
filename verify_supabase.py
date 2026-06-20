#!/usr/bin/env python3
"""Supabase/PostgreSQL verification helper.

This script checks the database connection and public table list for a Supabase or PostgreSQL
instance configured via .env.
"""

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    print('Missing dependency: install dotenv with `pip install python-dotenv`')
    raise

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:
    print('Missing dependency: install psycopg2 with `pip install psycopg2-binary`')
    raise

load_dotenv()

DATABASE_URL = os.getenv('DATABASE_URL')
USE_SQLITE = os.getenv('USE_SQLITE', 'false').lower() == 'true'
DB_SSLMODE = os.getenv('DB_SSLMODE')

print('USE_SQLITE=', USE_SQLITE)
print('DATABASE_URL=', DATABASE_URL or '<not set>')
print('DB_SSLMODE=', DB_SSLMODE or '<not set>')

if USE_SQLITE:
    print('ERROR: USE_SQLITE is true. Set USE_SQLITE=false to verify Supabase/PostgreSQL.')
    raise SystemExit(1)

if not DATABASE_URL:
    print('ERROR: DATABASE_URL is not configured in .env.')
    raise SystemExit(1)

try:
    conn_params = {'cursor_factory': RealDictCursor}
    if DB_SSLMODE:
        conn = psycopg2.connect(DATABASE_URL, sslmode=DB_SSLMODE, **conn_params)
    else:
        conn = psycopg2.connect(DATABASE_URL, **conn_params)

    with conn:
        with conn.cursor() as cursor:
            cursor.execute('SELECT version()')
            version = cursor.fetchone()
            print('Connected to database:', version)

            cursor.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name")
            tables = [row['table_name'] for row in cursor.fetchall()]
            print('Public tables found:', tables)

            if 'users' in tables:
                print('✓ `users` table exists')
            if 'transactions' in tables:
                print('✓ `transactions` table exists')

except Exception as exc:
    print('ERROR: Could not connect to the database or query tables.')
    print(exc)
    raise
