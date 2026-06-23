# Seed approved timesheets for given employee identifiers and run automated payroll
import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main


def seed_and_run(payroll_period, pay_date, employee_ids, processed_by='seed'):
    # Ensure DB helper available
    with main.get_db() as conn:
        try:
            main.ensure_timesheets_table(conn)
        except Exception:
            pass
        for eid in employee_ids:
            work_date = pay_date
            try:
                conn.execute(
                    "INSERT INTO timesheets (employee_id, work_date, hours_worked, is_present, status, approved_by, approved_at) VALUES (%s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)",
                    (str(eid), work_date, 8, 1, 'approved', 'seed')
                )
            except Exception:
                try:
                    conn.execute(
                        "INSERT INTO timesheets (employee_id, work_date, hours_worked, is_present, status, approved_by, approved_at) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                        (str(eid), work_date, 8, 1, 'approved', 'seed')
                    )
                except Exception as e:
                    print('Failed to insert timesheet for', eid, 'error:', e)
        try:
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass

    print('Calling process_payroll_run_automated...')
    try:
        rid = main.process_payroll_run_automated(payroll_period, pay_date, employee_ids, processed_by=processed_by)
        print('Payroll run id:', rid)
    except Exception as e:
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument('--period', default=datetime.now().strftime('%Y-%m'))
    p.add_argument('--date', default=datetime.now().strftime('%Y-%m-%d'))
    p.add_argument('--ids', nargs='+', required=True, help='employee ids (numeric or code)')
    p.add_argument('--by', default='seed')
    args = p.parse_args()
    seed_and_run(args.period, args.date, args.ids, processed_by=args.by)
