import sqlite3
conn = sqlite3.connect('ngo.db')
c = conn.cursor()
c.execute("PRAGMA table_info(payroll_details)")
cols = c.fetchall()
print('payroll_details columns:')
for col in cols:
    print(col)
conn.close()