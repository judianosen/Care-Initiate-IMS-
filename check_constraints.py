import psycopg2
import os

DIRECT_URL = os.getenv(
    "DIRECT_URL",
    "postgresql://postgres.qlwpckqzsispkjmcjzyj:[YOUR-PASSWORD]@aws-0-eu-west-1.pooler.supabase.com:5432/postgres",
)

conn = psycopg2.connect(DIRECT_URL)
with conn.cursor() as cur:
    # Query constraints
    cur.execute("""
        SELECT conname, pg_get_constraintdef(oid) 
        FROM pg_constraint 
        WHERE conrelid = (SELECT oid FROM pg_class WHERE relname='procurement_requests' AND relnamespace=(SELECT oid FROM pg_namespace WHERE nspname='public'))
    """)
    print("=== procurement_requests constraints ===")
    for row in cur.fetchall():
        print(f"Constraint: {row[0]}")
        print(f"Definition: {row[1]}")
        print()
    
    cur.execute("""
        SELECT conname, pg_get_constraintdef(oid) 
        FROM pg_constraint 
        WHERE conrelid = (SELECT oid FROM pg_class WHERE relname='transactions' AND relnamespace=(SELECT oid FROM pg_namespace WHERE nspname='public'))
    """)
    print("\n=== transactions constraints ===")
    for row in cur.fetchall():
        print(f"Constraint: {row[0]}")
        print(f"Definition: {row[1]}")
        print()
