"""
Sync payroll_details for a specific payroll run using timesheet data
for a chosen month/year. Uses main.py resolution and calculation logic.
Run from project root: python tools/sync_payroll_run_with_timesheet.py
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import main

RUN_ID = 71
MONTH = 1
YEAR = 2024

print(f"Syncing payroll run {RUN_ID} using timesheets for {YEAR}-{MONTH:02d}...")


def recalc_from_days(payroll_detail: dict, updated_days_worked: float) -> dict:
    basic_salary = float(payroll_detail.get("basic_salary") or 0)

    if updated_days_worked > 0:
        new_basic_salary_current_month = round((basic_salary / 30) * updated_days_worked, 2)
    else:
        new_basic_salary_current_month = basic_salary

    new_housing_allowance = round(new_basic_salary_current_month * 0.20, 2)
    new_transportation_allowance = round(new_basic_salary_current_month * 0.10, 2)
    total_salary_allowances = float(payroll_detail.get("total_allowances") or 0) - (
        float(payroll_detail.get("housing_allowance") or 0)
        + float(payroll_detail.get("transportation_allowance") or 0)
    )
    new_total_allowances = round(
        new_housing_allowance + new_transportation_allowance + total_salary_allowances, 2
    )
    new_gross_salary = round(new_basic_salary_current_month + new_total_allowances, 2)
    new_paye = round(max(new_gross_salary * 0.10, 0), 2)
    new_pension_employee = round(new_basic_salary_current_month * 0.08, 2)
    new_pension_employer = round(new_basic_salary_current_month * 0.10, 2)
    new_nhf = round(new_basic_salary_current_month * 0.025, 2)
    new_nhis = round(new_basic_salary_current_month * 0.05, 2)
    new_nsitf = round(new_gross_salary * 0.01, 2)
    new_loan = float(payroll_detail.get("loan_deduction") or payroll_detail.get("loan") or 0)
    new_other_deductions = float(payroll_detail.get("other_deductions") or 0)
    new_total_deductions = round(
        new_paye + new_pension_employee + new_nhf + new_nhis + new_nsitf + new_loan + new_other_deductions,
        2,
    )
    new_net_salary = round(new_gross_salary - new_total_deductions, 2)
    new_annual_gross_pay = round(new_gross_salary * 12, 2)
    new_taxable_income_annual = round(max((new_gross_salary - new_pension_employee) * 12, 0), 2)
    new_annual_paye = round(new_paye * 12, 2)

    return {
        "days_worked": updated_days_worked,
        "basic_salary_current_month": new_basic_salary_current_month,
        "housing_allowance": new_housing_allowance,
        "transportation_allowance": new_transportation_allowance,
        "total_allowances": new_total_allowances,
        "gross_salary": new_gross_salary,
        "gross_pay": new_gross_salary,
        "annual_gross_pay": new_annual_gross_pay,
        "pension_employee": new_pension_employee,
        "pension_employer": new_pension_employer,
        "nhf": new_nhf,
        "nhis": new_nhis,
        "nsitf": new_nsitf,
        "paye": new_paye,
        "monthly_paye": new_paye,
        "income_tax": new_paye,
        "total_deductions": new_total_deductions,
        "net_salary": new_net_salary,
        "net_pay": new_net_salary,
        "taxable_income_annual": new_taxable_income_annual,
        "annual_paye": new_annual_paye,
    }


updated_count = 0
totals = None
run_totals_updated = False

with main.get_db() as conn:
    details = conn.execute(
        "SELECT * FROM payroll_details WHERE payroll_run_id = %s ORDER BY id",
        (RUN_ID,),
    ).fetchall()

    if not details:
        print(f"No payroll details found for run {RUN_ID}.")
        sys.exit(1)

    for detail in details:
        detail_dict = dict(detail)
        emp_id = detail_dict.get("employee_id")
        if not emp_id:
            continue

        updated_days_worked = main.calculate_days_worked(emp_id, MONTH, YEAR, detail_dict)
        resolved = main.resolve_timesheet_employee_identifier(emp_id, detail_dict, MONTH, YEAR)
        calc = recalc_from_days(detail_dict, float(updated_days_worked or 0))

        print(
            f"  detail {detail_dict['id']}: employee {emp_id} -> timesheet {resolved}, "
            f"days_worked {detail_dict.get('days_worked')} -> {calc['days_worked']}, "
            f"gross {detail_dict.get('gross_salary')} -> {calc['gross_salary']}, "
            f"net {detail_dict.get('net_salary')} -> {calc['net_salary']}"
        )

        conn.execute(
            """
            UPDATE payroll_details
            SET days_worked = %s,
                total_allowances = %s,
                allowances_total = %s,
                gross_pay = %s,
                gross_salary = %s,
                annual_gross_pay = %s,
                pension_employee = %s,
                pension_employer = %s,
                nhf = %s,
                nhis = %s,
                nsitf = %s,
                paye = %s,
                net_pay = %s,
                updated_at = datetime('now')
            WHERE id = %s
            """,
            (
                calc["days_worked"],
                calc["total_allowances"],
                calc["total_allowances"],
                calc["gross_pay"],
                calc["gross_salary"],
                calc["annual_gross_pay"],
                calc["pension_employee"],
                calc["pension_employer"],
                calc["nhf"],
                calc["nhis"],
                calc["nsitf"],
                calc["paye"],
                calc["net_pay"],
                detail_dict["id"],
            ),
        )
        updated_count += 1

    conn.commit()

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
        (RUN_ID,),
    ).fetchone()

    try:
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
                totals["total_employees"],
                totals["total_gross"],
                totals["total_deductions"],
                totals["total_tax"],
                totals["total_pension"],
                totals["total_net"],
                RUN_ID,
            ),
        )
        conn.commit()
        run_totals_updated = True
    except Exception as exc:
        conn.rollback()
        run_totals_updated = False
        print(f"Warning: payroll_details synced, but payroll_runs totals not updated: {exc}")

print(f"Updated {updated_count} payroll detail(s) for run {RUN_ID} using {YEAR}-{MONTH:02d} timesheets.")
print(
    f"Detail totals: gross={totals['total_gross']}, deductions={totals['total_deductions']}, "
    f"net={totals['total_net']}"
)
if run_totals_updated:
    print("Payroll run header totals updated.")
else:
    print("Payroll run header totals left unchanged (detail rows are synced).")
