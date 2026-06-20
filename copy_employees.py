import sqlite3

# Source database (working directory)
source_conn = sqlite3.connect('ngo.db')
source_conn.row_factory = sqlite3.Row
source_c = source_conn.cursor()

# Destination database (server location)
dest_conn = sqlite3.connect('C:/Users/Administrator/ngo.db')
dest_c = dest_conn.cursor()

# Check if employees table exists in destination
dest_c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='employees'")
if not dest_c.fetchone():
    print('Employees table does not exist in destination, creating...')
    # Copy table structure
    source_c.execute('SELECT sql FROM sqlite_master WHERE type="table" AND name="employees"')
    create_sql = source_c.fetchone()[0]
    dest_c.execute(create_sql)
    dest_conn.commit()

# Copy employees data
source_c.execute('SELECT * FROM employees')
employees = source_c.fetchall()
print(f'Found {len(employees)} employees to copy')

for emp in employees:
    # Convert Row to dict for easier handling
    emp_dict = dict(emp)

    # Map source columns to destination columns
    mapped_dict = {}
    for key, value in emp_dict.items():
        if key == 'bank_account':
            # Skip this, it's not in destination
            continue
        elif key == 'termination_date':
            # Skip this, it's not in destination
            continue
        else:
            mapped_dict[key] = value

    # Handle missing columns in destination
    dest_columns = ['id', 'employee_id', 'first_name', 'last_name', 'employment_type', 'email', 'phone', 'date_of_birth', 'hire_date', 'department', 'position', 'basic_salary', 'address', 'bank_name', 'bank_account_number', 'bank_account_name', 'tax_id', 'pension_fund', 'emergency_contact_name', 'emergency_contact_phone', 'is_active', 'created_at', 'updated_at', 'full_name', 'designation', 'monthly_salary']

    # Create values list in the correct order
    values = []
    for col in dest_columns:
        values.append(mapped_dict.get(col))

    placeholders = ', '.join(['?'] * len(dest_columns))
    columns_str = ', '.join(dest_columns)

    # Insert or replace
    try:
        dest_c.execute(f'INSERT OR REPLACE INTO employees ({columns_str}) VALUES ({placeholders})', values)
        print(f'Inserted employee {mapped_dict.get("employee_id")}')
    except Exception as e:
        print(f'Error inserting employee {mapped_dict.get("employee_id")}: {e}')
        print(f'Columns: {columns_str}')
        print(f'Values: {values}')
        continue

dest_conn.commit()
print('Data transfer completed successfully')

source_conn.close()
dest_conn.close()