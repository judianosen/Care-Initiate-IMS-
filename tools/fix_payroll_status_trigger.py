"""Apply payroll status trigger fix and refresh payroll run 71 totals."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import main

MIGRATION = os.path.join(os.path.dirname(__file__), '..', 'migrations', '0002_fix_payroll_status_trigger.sql')
RUN_ID = 71


def apply_migration(conn):
    with open(MIGRATION, 'r', encoding='utf-8') as fh:
        sql = fh.read()
    conn.execute(sql)
    conn.commit()
    print('Applied migration: 0002_fix_payroll_status_trigger.sql')


def update_run_totals(conn, run_id: int):
    totals = conn.execute(
        """
        SELECT
            COUNT(*) AS total_employees,
            COALESCE(SUM(gross_salary), 0) AS total_gross,
            COALESCE(SUM(total_deductions), 0) AS total_deductions,
            COALESCE(SUM(paye), 0) AS total_tax,
            COALESCE(SUM(pension_employee), 0) AS total_pension,
            COALESCE(SUM(net_salary), 0) AS total_net
        FROM payroll_details
        WHERE payroll_run_id = %s
        """,
        (run_id,),
    ).fetchone()

    conn.execute(
        """
        UPDATE payroll_runs
        SET total_employees = %s,
            total_gross = %s,
            total_deductions = %s,
            total_tax = %s,
            total_pension = %s,
            total_net = %s,
            updated_at = datetime('now')
        WHERE id = %s
        """,
        (
            totals['total_employees'],
            totals['total_gross'],
            totals['total_deductions'],
            totals['total_tax'],
            totals['total_pension'],
            totals['total_net'],
            run_id,
        ),
    )
    conn.commit()
    print(f'Updated payroll run {run_id} totals:', dict(totals))


if __name__ == '__main__':
    with main.get_db() as conn:
        apply_migration(conn)
        update_run_totals(conn, RUN_ID)
