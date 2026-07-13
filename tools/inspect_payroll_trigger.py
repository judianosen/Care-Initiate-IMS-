"""Inspect payroll_runs trigger and payroll_status enum."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import main

with main.get_db() as conn:
    enums = conn.execute(
        """
        SELECT e.enumlabel
        FROM pg_type t
        JOIN pg_enum e ON t.oid = e.enumtypid
        WHERE t.typname = 'payroll_status'
        ORDER BY e.enumsortorder
        """
    ).fetchall()
    print('payroll_status enum values:', [r['enumlabel'] for r in enums])

    triggers = conn.execute(
        """
        SELECT tgname, pg_get_triggerdef(oid) AS def
        FROM pg_trigger
        WHERE tgrelid = 'payroll_runs'::regclass AND NOT tgisinternal
        """
    ).fetchall()
    print('\nTriggers on payroll_runs:')
    for t in triggers:
        print(t['tgname'])
        print(t['def'])
        print()

    funcs = conn.execute(
        """
        SELECT proname, pg_get_functiondef(oid) AS def
        FROM pg_proc
        WHERE proname ILIKE '%payroll%status%'
        """
    ).fetchall()
    print('\nRelated functions:')
    for f in funcs:
        print(f['proname'])
        print(f['def'])
        print()
