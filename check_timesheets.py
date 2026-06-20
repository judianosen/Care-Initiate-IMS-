import sqlite3

conn = sqlite3.connect('ngo.db')
c = conn.cursor()

# Check existing entries
c.execute('SELECT * FROM timesheets WHERE employee_id = "CR-005" AND work_date = "2026-05-12"')
results = c.fetchall()
print(f'Existing entries for CR-005 on 2026-05-12: {len(results)}')
for row in results:
    print(row)

# Check all constraints
c.execute("SELECT * FROM sqlite_master WHERE type='index' AND tbl_name='timesheets'")
indexes = c.fetchall()
print(f'\nIndexes on timesheets: {len(indexes)}')
for idx in indexes:
    print(idx)

# Check CREATE statement
c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='timesheets'")
create_stmt = c.fetchone()
print(f'\nTimesheets CREATE statement:')
if create_stmt:
    print(create_stmt[0])
else:
    print('No CREATE statement found')

conn.close()