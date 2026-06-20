from dotenv import load_dotenv
import os

load_dotenv()

print("\n=== ENVIRONMENT CHECK ===")
print("DATABASE_URL =", os.getenv("DATABASE_URL"))
print("SUPABASE_URL =", os.getenv("REACT_APP_SUPABASE_URL"))
print("CURRENT FILE PATH =", os.getcwd())
print("=========================\n")