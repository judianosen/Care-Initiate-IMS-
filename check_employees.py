import sqlite3

conn = sqlite3.connect(r"C:\Users\Administrator\Desktop\ngo_accounting_v7\ngo.db")
cur = conn.cursor()

cur.execute("""
SELECT id, full_name, hire_date, date_of_birth,
       actual_start_date_of_contract,
       actual_end_date_of_contract
FROM employees
LIMIT 20
""")

for row in cur.fetchall():
    print(row)

conn.close()