from database import engine

def test_connection():
    try:
        with engine.connect() as conn:
            conn.execute("SELECT 1")
        print("✅ Supabase Postgres connection OK")
    except Exception as e:
        print("❌ DB connection failed:", e)

if __name__ == "__main__":
    test_connection()
