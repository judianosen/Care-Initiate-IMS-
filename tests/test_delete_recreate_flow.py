import sys, os, requests
from requests.sessions import Session
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

BASE_URL = "http://localhost:8000"

# Create a session to maintain cookies
session = Session()

# Step 1: Login to get admin session
print("\n[Step 1] Logging in as admin...")
login_response = session.post(
    f"{BASE_URL}/login",
    data={"username": "johnmanager", "password": "Test1234", "role": "admin"}
)
print(f"  Login status: {login_response.status_code}")
if login_response.status_code not in (200, 303):
    print(f"  ERROR: Login failed: {login_response.text[:200]}")
    sys.exit(1)
print("  ✓ Logged in successfully")

# Step 2: Create a test user
TEST_USERNAME = "test_flow_user"
TEST_PASSWORD = "PassTest123"
TEST_EMAIL = "test_flow@example.com"

print(f"\n[Step 2] Creating test user '{TEST_USERNAME}'...")
create_response = session.post(
    f"{BASE_URL}/admin/create-user",
    data={
        "username": TEST_USERNAME,
        "password": TEST_PASSWORD,
        "role": "staff",
        "email": TEST_EMAIL
    }
)
print(f"  Create status: {create_response.status_code}")
location = create_response.headers.get('location', '')
if 'success' in location:
    print(f"  ✓ User created successfully")
elif 'error' in location:
    print(f"  ERROR in location: {location}")
    sys.exit(1)
else:
    print(f"  Unknown response location: {location}")

# Step 3: Delete the user
print(f"\n[Step 3] Deleting user '{TEST_USERNAME}'...")
delete_response = session.post(
    f"{BASE_URL}/admin/delete-user",
    data={"username": TEST_USERNAME}
)
print(f"  Delete status: {delete_response.status_code}")
location = delete_response.headers.get('location', '')
if 'success' in location:
    print(f"  ✓ User deleted successfully")
elif 'error' in location:
    print(f"  ERROR in location: {location}")
    sys.exit(1)
else:
    print(f"  Unknown response location: {location}")

# Step 4: Re-create the same username (THIS IS THE KEY TEST)
print(f"\n[Step 4] Re-creating user '{TEST_USERNAME}' (the critical test)...")
recreate_response = session.post(
    f"{BASE_URL}/admin/create-user",
    data={
        "username": TEST_USERNAME,
        "password": TEST_PASSWORD,
        "role": "staff",
        "email": TEST_EMAIL
    }
)
print(f"  Recreate status: {recreate_response.status_code}")
location = recreate_response.headers.get('location', '')
if 'success' in location:
    print(f"  ✓ User RE-CREATED successfully! ✓✓✓")
    print(f"\n🎉 SUCCESS: Delete → Recreate flow works!")
elif 'error' in location:
    error_msg = location.split('error=')[-1] if 'error=' in location else location
    print(f"  ✗ ERROR in recreate: {error_msg}")
    print(f"\n❌ FAILED: Could not recreate user after delete")
    sys.exit(1)
else:
    print(f"  Unknown response location: {location}")
    sys.exit(1)

# Step 5: Clean up
print(f"\n[Step 5] Cleaning up...")
session.post(f"{BASE_URL}/admin/delete-user", data={"username": TEST_USERNAME})
print(f"  ✓ Cleanup complete")

print("\n" + "="*60)
print("All tests passed! The delete→recreate issue is fixed.")
print("="*60)
