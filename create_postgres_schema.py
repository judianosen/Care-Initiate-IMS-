# PostgreSQL schema for main tables (edit as needed for your app)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    employee_id VARCHAR(255),
    username VARCHAR(255) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    email VARCHAR(255),
    role VARCHAR(50) DEFAULT 'staff',
    is_active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS employees (
    id SERIAL PRIMARY KEY,
    employee_id VARCHAR(255) UNIQUE NOT NULL,
    first_name VARCHAR(255),
    last_name VARCHAR(255),
    email VARCHAR(255),
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS transactions (
    id SERIAL PRIMARY KEY,
    date DATE,
    pv_number VARCHAR(255),
    reference VARCHAR(255),
    description TEXT,
    type VARCHAR(50),
    amount NUMERIC,
    month INTEGER,
    project VARCHAR(255),
    main_account VARCHAR(255),
    main_account_code VARCHAR(255),
    sub_account VARCHAR(255),
    sub_account_code VARCHAR(255),
    wht_applied INTEGER,
    wht_rate NUMERIC,
    wht_amount NUMERIC,
    net_amount NUMERIC
);

-- Add more tables as needed, following the above pattern.
"""

import psycopg2
import os


# Use DIRECT_URL for migrations

DIRECT_URL = os.getenv('DIRECT_URL', 'postgresql://postgres.qlwpckqzsispkjmcjzyj:[YOUR-PASSWORD]@aws-0-eu-west-1.pooler.supabase.com:5432/postgres')

def main():
    conn = psycopg2.connect(DIRECT_URL)
    with conn.cursor() as cur:
        cur.execute(SCHEMA_SQL)
        print("Schema created/verified.")
    conn.commit()
    conn.close()

if __name__ == '__main__':
    main()
