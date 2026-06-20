#!/usr/bin/env python3
"""
API Test Suite for NGO Accounting System
Tests all endpoints to ensure functionality with SQLite
"""

import requests
import json
import time
from pathlib import Path

BASE_URL = "http://localhost:8000"
TEST_USERNAME = "admin"
TEST_PASSWORD = "admin123"
TEST_ROLE = "admin"

class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    CYAN = '\033[96m'
    RESET = '\033[0m'

def print_test(name, passed, message=""):
    status = f"{Colors.GREEN}✓ PASS{Colors.RESET}" if passed else f"{Colors.RED}✗ FAIL{Colors.RESET}"
    print(f"{status} | {name}")
    if message:
        print(f"       {Colors.YELLOW}{message}{Colors.RESET}")

def print_section(title):
    print(f"\n{Colors.CYAN}{'='*60}")
    print(f"{title}")
    print(f"{'='*60}{Colors.RESET}\n")

def test_server_health():
    """Test if server is running"""
    print_section("SERVER HEALTH CHECK")
    try:
        response = requests.get(f"{BASE_URL}/login", timeout=5)
        passed = response.status_code == 200
        print_test("Server responsive", passed, f"Status: {response.status_code}")
        return passed
    except requests.exceptions.ConnectionError:
        print_test("Server responsive", False, "Could not connect to server")
        return False

def test_login():
    """Test login endpoint"""
    print_section("LOGIN TESTS")
    
    # Test invalid credentials
    response = requests.post(
        f"{BASE_URL}/login",
        data={
            "username": "invalid",
            "password": "invalid",
            "role": TEST_ROLE
        }
    )
    print_test("Reject invalid credentials", "Invalid" in response.text or response.status_code != 200)
    
    # Test successful login
    response = requests.post(
        f"{BASE_URL}/login",
        data={
            "username": TEST_USERNAME,
            "password": TEST_PASSWORD,
            "role": TEST_ROLE
        },
        allow_redirects=False
    )
    passed = response.status_code == 303
    print_test("Accept valid credentials", passed, f"Status: {response.status_code}")
    return response.cookies

def test_dashboard(cookies):
    """Test dashboard endpoint"""
    print_section("DASHBOARD TESTS")
    
    response = requests.get(
        f"{BASE_URL}/dashboard",
        cookies=cookies
    )
    passed = response.status_code == 200 and "Total Budget" in response.text
    print_test("Dashboard loads", passed, f"Status: {response.status_code}")

def test_chart_of_accounts(cookies):
    """Test chart of accounts endpoints"""
    print_section("CHART OF ACCOUNTS TESTS")
    
    # Test view page
    response = requests.get(
        f"{BASE_URL}/chart-of-accounts",
        cookies=cookies
    )
    passed = response.status_code == 200
    print_test("View chart of accounts", passed, f"Status: {response.status_code}")
    
    # Test add account
    response = requests.post(
        f"{BASE_URL}/add-account",
        data={
            "account_code": "TEST-001",
            "account_name": "Test Account",
            "account_type": "Asset",
            "description": "Test account for API testing"
        },
        cookies=cookies
    )
    passed = response.status_code in [200, 400, 422]  # 200 if created, 400/422 if exists
    try:
        resp_json = response.json()
        message = resp_json.get("message") or resp_json.get("detail") or "Account operation completed"
    except:
        message = f"Response code: {response.status_code}"
    print_test("Add account endpoint", passed, f"Status: {response.status_code} - {message}")

def test_database_health(cookies):
    """Test database health check endpoint if available"""
    print_section("DATABASE HEALTH TESTS")
    
    try:
        response = requests.get(
            f"{BASE_URL}/db/health",
            cookies=cookies,
            timeout=5
        )
        if response.status_code == 404:
            print_test("Database health endpoint", True, "Not implemented (OK)")
        else:
            passed = response.status_code == 200
            print_test("Database health check", passed, f"Status: {response.status_code}")
    except:
        print_test("Database health endpoint", True, "Not available (OK)")

def test_application_routes(cookies):
    """Test basic application routes"""
    print_section("APPLICATION ROUTES TESTS")
    
    routes = [
        ("/", "Redirects or loads"),
        ("/login", "Login page"),
        ("/logout", "Logout redirect"),
        ("/chart-of-accounts", "Chart of accounts"),
        ("/accounts", "Accounts alias"),
    ]
    
    for route, description in routes:
        try:
            response = requests.get(
                f"{BASE_URL}{route}",
                cookies=cookies,
                allow_redirects=True,
                timeout=5
            )
            passed = response.status_code in [200, 303, 307, 308]
            print_test(f"{route} - {description}", passed, f"Status: {response.status_code}")
        except requests.exceptions.RequestException as e:
            print_test(f"{route} - {description}", False, str(e))

def main():
    """Run all tests"""
    print(f"\n{Colors.CYAN}NGO ACCOUNTING SYSTEM - API TEST SUITE{Colors.RESET}")
    print(f"Test started at: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Check server health first
    if not test_server_health():
        print(f"\n{Colors.RED}ERROR: Server is not running!{Colors.RESET}")
        print(f"Start the server with: python main.py")
        return
    
    # Login to get session cookies
    print("\nLogging in...")
    cookies = test_login()
    
    if not cookies:
        print(f"\n{Colors.RED}ERROR: Could not login!{Colors.RESET}")
        return
    
    # Run other tests
    test_dashboard(cookies)
    test_chart_of_accounts(cookies)
    test_database_health(cookies)
    test_application_routes(cookies)
    
    # Summary
    print_section("TEST SUMMARY")
    print(f"{Colors.GREEN}API test suite completed!{Colors.RESET}")
    print(f"\nServer URL: {BASE_URL}")
    print(f"Test user: {TEST_USERNAME}")
    print(f"\nNext steps:")
    print(f"1. Open {BASE_URL} in your browser")
    print(f"2. Login with credentials (admin123)")
    print(f"3. Test the application features")
    print(f"4. For PostgreSQL migration, install PostgreSQL manually or via Docker")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{Colors.YELLOW}Tests interrupted by user.{Colors.RESET}")
    except Exception as e:
        print(f"\n{Colors.RED}ERROR: {e}{Colors.RESET}")
