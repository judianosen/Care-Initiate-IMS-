import sqlite3
from datetime import datetime, date

def test_timesheet_payroll_integration():
    """Test the timesheet-payroll integration"""
    conn = sqlite3.connect('ngo.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Get first employee
    employee = cursor.execute("SELECT * FROM employees LIMIT 1").fetchone()
    if not employee:
        print("No employees found")
        return

    employee_id = employee['employee_id']
    print(f"Testing with employee: {employee['full_name']} (ID: {employee_id})")

    # Create sample timesheets for current month
    today = date.today()
    month = today.month
    year = today.year

    # Insert 5 approved timesheets for this month
    for day in range(1, 6):
        work_date = f"{year}-{month:02d}-{day:02d}"
        cursor.execute("""
            INSERT INTO timesheets (employee_id, work_date, hours_worked, is_present, project, task_description, status, approved_at, created_at)
            VALUES (?, ?, 8.0, 1, 'Test Project', 'Test task', 'approved', ?, ?)
        """, (employee_id, work_date, datetime.now(), datetime.now()))

    conn.commit()
    print(f"Inserted 5 approved timesheets for {month}/{year}")

    # Test the calculate_days_worked function
    result = cursor.execute("""
        SELECT COUNT(*) as days_worked, SUM(hours_worked)/8.0 as equivalent_days
        FROM timesheets
        WHERE employee_id = ?
          AND strftime('%Y', work_date) = ?
          AND strftime('%m', work_date) = ?
          AND is_present = 1
          AND status = 'approved'
    """, (employee_id, str(year), f"{month:02d}")).fetchone()

    days_worked = result['equivalent_days'] if result['equivalent_days'] else result['days_worked']
    print(f"Calculated days worked: {days_worked}")

    # Test payroll calculation
    basic_salary = employee['basic_salary'] or employee['monthly_salary'] or 0
    daily_rate = basic_salary / 30  # Assuming 30 days per month
    calculated_pay = days_worked * daily_rate

    print(f"Basic salary: {basic_salary}")
    print(f"Daily rate: {daily_rate}")
    print(f"Calculated pay for {days_worked} days: {calculated_pay}")

    conn.close()
    print("Test completed successfully!")

if __name__ == "__main__":
    test_timesheet_payroll_integration()