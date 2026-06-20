#!/usr/bin/env python3
import sys
sys.path.insert(0, 'C:/Users/Administrator/Desktop/ngo_accounting_v7')
from db_postgres import get_db

with get_db() as conn:
    # Get check constraint details
    result = conn.execute("""
        SELECT con.conname, pg_get_constraintdef(con.oid)
        FROM pg_constraint con
        JOIN pg_class rel ON con.conrelid = rel.oid
        WHERE rel.relname = 'procurement_requests'
        AND con.contype = 'c'
    """).fetchall()
    
    print("Check constraints on procurement_requests:")
    for row in result:
        print(f"  Constraint: {row}")
