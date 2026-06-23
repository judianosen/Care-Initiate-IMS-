import importlib, sys, os, csv
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
main = importlib.import_module('main')

def export_paye(run_id=2, out_path='scripts/schedule_paye_run_2.csv'):
    try:
        run = main.get_payroll_run(run_id)
    except Exception:
        run = None

    if not run:
        runs = main.get_payroll_runs()
        run = runs[0] if runs else None

    if not run:
        print('No payroll run found')
        return

    # Avoid DB join type-mismatch by fetching payroll_details and employees separately
    with main.get_db() as conn:
        try:
            pd_rows = conn.execute("SELECT * FROM payroll_details WHERE payroll_run_id = %s ORDER BY id", (int(run['id'] if isinstance(run, dict) and run.get('id') else (run[0] if hasattr(run, '__len__') else run)),)).fetchall()
        except Exception:
            pd_rows = conn.execute("SELECT * FROM payroll_details WHERE payroll_run_id = ? ORDER BY id", (int(run['id'] if isinstance(run, dict) and run.get('id') else (run[0] if hasattr(run, '__len__') else run)),)).fetchall()

        # load employees into maps
        emp_rows = conn.execute("SELECT * FROM employees").fetchall()
        emp_by_db_id = {}
        emp_by_empid = {}
        for e in emp_rows:
            d = dict(e) if isinstance(e, dict) else e
            if d.get('id') is not None:
                emp_by_db_id[int(d.get('id'))] = d
            if d.get('employee_id'):
                emp_by_empid[str(d.get('employee_id'))] = d

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['Employee ID', 'Name', 'PAYE Amount', 'TIN'])
        for r in pd_rows:
            rec = dict(r) if isinstance(r, dict) else r
            # resolve employee display name
            emp = None
            # try numeric employee_id (db id)
            try:
                eid_val = rec.get('employee_id')
                if isinstance(eid_val, int) or (isinstance(eid_val, str) and str(eid_val).isdigit()):
                    emp = emp_by_db_id.get(int(eid_val))
            except Exception:
                emp = None
            # fallback to matching by employee_code -> employees.employee_id
            if not emp:
                code = rec.get('employee_code') or rec.get('employee_id')
                if code:
                    emp = emp_by_empid.get(str(code))

            name = ''
            tin = ''
            empid_out = rec.get('employee_code') or rec.get('employee_id') or ''
            if emp:
                name = emp.get('first_name', '') + ' ' + emp.get('last_name', '')
                tin = emp.get('tax_id') or ''
                empid_out = emp.get('employee_id') or emp.get('id')

            paye = float(rec.get('paye') or rec.get('monthly_paye') or 0)
            writer.writerow([empid_out, name.strip(), f"{paye:.2f}", tin])

    print('Exported PAYE schedule to', out_path)

if __name__ == '__main__':
    export_paye()
