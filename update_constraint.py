#!/usr/bin/env python3
"""Update procurement_requests status constraint."""
import sys
sys.path.insert(0, 'C:/Users/Administrator/Desktop/ngo_accounting_v7')
from db_postgres import get_db

def update_constraint():
    with get_db() as conn:
        # Drop the old constraint
        conn.execute("""
            ALTER TABLE procurement_requests
            DROP CONSTRAINT chk_procurement_status
        """)
        
        # Add the new constraint with all allowed statuses
        conn.execute("""
            ALTER TABLE procurement_requests
            ADD CONSTRAINT chk_procurement_status CHECK (
                status IN (
                    'Draft',
                    'Pending',
                    'Submitted',
                    'Procurement Officer Approved',
                    'Finance Approved',
                    'Executive Director Approved',
                    'Approved',
                    'Rejected',
                    'In Progress',
                    'Completed',
                    'Cancelled',
                    'RFQs Sent'
                )
            )
        """)
        conn.commit()
        print("✓ Constraint updated successfully")

if __name__ == '__main__':
    try:
        update_constraint()
    except Exception as e:
        print(f"✗ Error: {e}", file=sys.stderr)
        sys.exit(1)
