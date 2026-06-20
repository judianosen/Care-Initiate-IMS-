import sqlite3

conn = sqlite3.connect('C:/Users/Administrator/Desktop/ngo_accounting_v7/ngo.db')
cur = conn.cursor()

inactive_ids = ['CR-003', 'CR-002', 'CR-0010']

print('Deleting inactive employees and their related records...')

for emp_id in inactive_ids:
    print(f'Deleting employee {emp_id}...')
    
    # Delete the employee (CASCADE will delete related records)
    cur.execute('DELETE FROM employees WHERE employee_id = ?', (emp_id,))
    
    # Set user employee_id to NULL if linked
    cur.execute('UPDATE users SET employee_id = NULL WHERE employee_id = ?', (emp_id,))
    
    print(f'  Deleted employee {emp_id} and updated linked users')

conn.commit()
conn.close()

print('Done!')