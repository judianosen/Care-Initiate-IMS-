import importlib, sys, os, traceback

# Ensure workspace root on path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
main = importlib.import_module('main')


def resolve_to_ids(refs):
    ids = []
    for r in refs:
        try:
            emp = main.get_employee_by_reference(r)
            if not emp:
                print(f"No employee found for reference: {r}")
                continue
            if isinstance(emp, dict) and emp.get('id') is not None:
                ids.append(int(emp.get('id')))
            else:
                try:
                    ids.append(int(emp[0]))
                except Exception:
                    print(f"Could not parse id for employee {r}: {emp}")
        except Exception:
            traceback.print_exc()
    return ids


def ensure_columns_and_defaults(ids, grade='G1', step='01'):
    """Ensure employees have grade/step, ensure salary_scales exists and has a default, and insert approved timesheets if missing."""
    with main.get_db() as conn:
        # Ensure columns exist
        try:
            cols = conn.execute("SELECT column_name FROM information_schema.columns WHERE table_name = %s", ('employees',)).fetchall()
            existing_cols = [r['column_name'] if isinstance(r, dict) and 'column_name' in r else r[0] for r in cols]
        except Exception:
            try:
                cols = conn.execute("PRAGMA table_info('employees')").fetchall()
                existing_cols = [ (r['name'] if isinstance(r, dict) and 'name' in r else (r[1] if len(r) > 1 else None)) for r in cols ]
            except Exception:
                existing_cols = []

        if 'grade_level' not in existing_cols:
            try:
                conn.execute("ALTER TABLE employees ADD COLUMN grade_level VARCHAR(50)")
                conn.commit()
            except Exception:
                try:
                    conn.execute("ALTER TABLE employees ADD COLUMN grade_level TEXT")
                    conn.commit()
                except Exception:
                    pass

        if 'step' not in existing_cols:
            try:
                conn.execute("ALTER TABLE employees ADD COLUMN step VARCHAR(50)")
                conn.commit()
            except Exception:
                try:
                    conn.execute("ALTER TABLE employees ADD COLUMN step TEXT")
                    conn.commit()
                except Exception:
                    pass

        # Create salary_scales table if missing
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS salary_scales (
                    id SERIAL PRIMARY KEY,
                    grade_level VARCHAR(50),
                    step VARCHAR(50),
                    basic_salary NUMERIC(12,2) DEFAULT 0,
                    housing_allowance NUMERIC(12,2) DEFAULT 0,
                    transport_allowance NUMERIC(12,2) DEFAULT 0,
                    utility_allowance NUMERIC(12,2) DEFAULT 0,
                    medical_allowance NUMERIC(12,2) DEFAULT 0,
                    other_allowances NUMERIC(12,2) DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            try:
                conn.commit()
            except Exception:
                pass
        except Exception:
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS salary_scales (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        grade_level TEXT,
                        step TEXT,
                        basic_salary REAL DEFAULT 0,
                        housing_allowance REAL DEFAULT 0,
                        transport_allowance REAL DEFAULT 0,
                        utility_allowance REAL DEFAULT 0,
                        medical_allowance REAL DEFAULT 0,
                        other_allowances REAL DEFAULT 0,
                        created_at TEXT DEFAULT (datetime('now'))
                    )
                    """
                )
                try:
                    conn.commit()
                except Exception:
                    pass
            except Exception:
                pass

        # Insert default salary scale if missing
        try:
            ss = conn.execute("SELECT id FROM salary_scales WHERE grade_level = %s AND step = %s", (grade, step)).fetchone()
        except Exception:
            try:
                ss = conn.execute("SELECT id FROM salary_scales WHERE grade_level = %s AND step = %s", (grade, step)).fetchone()
            except Exception:
                ss = None

        if not ss:
            try:
                conn.execute(
                    "INSERT INTO salary_scales (grade_level, step, basic_salary, housing_allowance, transport_allowance, utility_allowance, medical_allowance, other_allowances) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (grade, step, 100000.00, 20000.00, 10000.00, 5000.00, 5000.00, 0.00)
                )
                try:
                    conn.commit()
                except Exception:
                    pass
            except Exception:
                try:
                    conn.execute(
                        "INSERT INTO salary_scales (grade_level, step, basic_salary, housing_allowance, transport_allowance, utility_allowance, medical_allowance, other_allowances) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (grade, step, 100000.00, 20000.00, 10000.00, 5000.00, 5000.00, 0.00)
                    )
                    try:
                        conn.commit()
                    except Exception:
                        pass
                except Exception:
                    pass

        # For each employee, seed grade/step if missing and create an approved timesheet for the payroll month if missing
        for i in ids:
            try:
                row = conn.execute("SELECT employee_id, grade_level, step FROM employees WHERE id = %s", (i,)).fetchone()
                if not row:
                    continue
                emp_ident = row.get('employee_id') if isinstance(row, dict) else row[0]
                gl = row.get('grade_level') if isinstance(row, dict) and 'grade_level' in row and row.get('grade_level') else (row[1] if len(row) > 1 else None)
                st = row.get('step') if isinstance(row, dict) and 'step' in row and row.get('step') else (row[2] if len(row) > 2 else None)
                if not gl or not st:
                    try:
                        conn.execute("UPDATE employees SET grade_level = %s, step = %s WHERE id = %s", (grade, step, i))
                        try:
                            conn.commit()
                        except Exception:
                            pass
                    except Exception:
                        pass

                # Check for approved timesheet in month
                try:
                    existing_ts = conn.execute("SELECT id FROM timesheets WHERE employee_id = %s AND to_char(work_date,'YYYY-MM') = %s AND status = %s", (emp_ident, '2026-06', 'approved')).fetchone()
                except Exception:
                    try:
                        existing_ts = conn.execute("SELECT id FROM timesheets WHERE employee_id = %s AND strftime('%Y-%m', work_date) = %s AND status = %s", (emp_ident, '2026-06', 'approved')).fetchone()
                    except Exception:
                        existing_ts = None

                if not existing_ts:
                    try:
                        conn.execute(
                            "INSERT INTO timesheets (employee_id, work_date, hours_worked, is_present, status, created_at) VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP)",
                            (emp_ident, '2026-06-15', 8, 1, 'approved')
                        )
                        try:
                            conn.commit()
                        except Exception:
                            pass
                    except Exception:
                        pass
            except Exception:
                traceback.print_exc()


def main_run(refs, payroll_period='2026-06', pay_date='2026-06-30'):
    ids = resolve_to_ids(refs)
    print('Resolved IDs:', ids)
    if not ids:
        print('No valid employee IDs to process.')
        return

    ensure_columns_and_defaults(ids)

    try:
        run_id = main.process_payroll_run_automated(payroll_period, pay_date, ids, processed_by='tester')
        print('Payroll run created:', run_id)
    except Exception:
        traceback.print_exc()


if __name__ == '__main__':
    refs = ['CR-003', 'CR-002', 'CR-005', 'CR-006']
    main_run(refs)
