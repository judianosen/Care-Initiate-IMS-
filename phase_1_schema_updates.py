#!/usr/bin/env python3
"""Phase 1: Database Schema Updates for New Procurement Workflow."""
import sys
sys.path.insert(0, 'C:/Users/Administrator/Desktop/ngo_accounting_v7')
from db_postgres import get_db

def phase_1_schema_updates():
    """Apply Phase 1 schema updates."""
    
    with get_db() as conn:
        print("PHASE 1: Database Schema Updates\n")
        
        # 1. Update procurement_requests status constraint
        print("1. Updating procurement_requests status constraint...")
        conn.execute("""
            ALTER TABLE procurement_requests
            DROP CONSTRAINT chk_procurement_status
        """)
        
        conn.execute("""
            ALTER TABLE procurement_requests
            ADD CONSTRAINT chk_procurement_status CHECK (
                status IN (
                    'Draft',
                    'Submitted',
                    'Pending Requester Approval',
                    'Pending Officer Approval',
                    'Pending Finance Approval',
                    'Pending ED Approval',
                    'RFQ Sent',
                    'Bid Analysis',
                    'Bid Authorized',
                    'Contract Ready',
                    'PO Signed',
                    'Awaiting Delivery',
                    'Completed',
                    'Rejected',
                    'Cancelled'
                )
            )
        """)
        print("   ✓ Status constraint updated\n")
        
        # 2. Create bid_analysis_approvals table
        print("2. Creating bid_analysis_approvals table...")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bid_analysis_approvals (
                id BIGSERIAL PRIMARY KEY,
                procurement_request_id BIGINT NOT NULL REFERENCES procurement_requests(id),
                approver_role VARCHAR NOT NULL,
                approver_name VARCHAR,
                status VARCHAR NOT NULL DEFAULT 'Pending',
                comments TEXT,
                approved_at TIMESTAMP WITH TIME ZONE,
                is_active BOOLEAN DEFAULT true,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                CONSTRAINT chk_bid_approver_role CHECK (
                    approver_role IN ('Head of Program', 'Logistics Officer', 'Finance Manager')
                ),
                CONSTRAINT chk_bid_approval_status CHECK (
                    status IN ('Pending', 'Approved', 'Rejected')
                )
            )
        """)
        print("   ✓ bid_analysis_approvals table created\n")
        
        # 3. Create procurement_documents table
        print("3. Creating procurement_documents table...")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS procurement_documents (
                id BIGSERIAL PRIMARY KEY,
                purchase_order_id BIGINT NOT NULL REFERENCES purchase_orders(id),
                document_type VARCHAR NOT NULL,
                file_name VARCHAR NOT NULL,
                file_path TEXT NOT NULL,
                file_size BIGINT,
                uploaded_by VARCHAR,
                uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                is_active BOOLEAN DEFAULT true,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                CONSTRAINT chk_document_type CHECK (
                    document_type IN (
                        'Delivery Note',
                        'Contract Completion Note',
                        'Service Completion Note',
                        'Invoice',
                        'Certificate of Acceptance',
                        'Goods Received Note'
                    )
                )
            )
        """)
        print("   ✓ procurement_documents table created\n")
        
        # 4. Create po_payment_schedule table
        print("4. Creating po_payment_schedule table...")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS po_payment_schedule (
                id BIGSERIAL PRIMARY KEY,
                purchase_order_id BIGINT NOT NULL REFERENCES purchase_orders(id),
                payment_order INTEGER NOT NULL,
                amount NUMERIC(15,2) NOT NULL,
                percentage NUMERIC(5,2),
                description VARCHAR,
                due_date DATE,
                milestone_name VARCHAR,
                paid_at TIMESTAMP WITH TIME ZONE,
                is_paid BOOLEAN DEFAULT false,
                is_active BOOLEAN DEFAULT true,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
            )
        """)
        print("   ✓ po_payment_schedule table created\n")
        
        # 5. Add columns to purchase_orders if not exists
        print("5. Updating purchase_orders table...")
        
        # Check existing columns
        result = conn.execute("""
            SELECT column_name FROM information_schema.columns 
            WHERE table_name = 'purchase_orders'
        """).fetchall()
        
        existing_cols = {row['column_name'] for row in result}
        
        if 'ed_signed_at' not in existing_cols:
            conn.execute("ALTER TABLE purchase_orders ADD COLUMN ed_signed_at TIMESTAMP WITH TIME ZONE")
            print("   ✓ Added ed_signed_at column")
        
        if 'ed_signed_by' not in existing_cols:
            conn.execute("ALTER TABLE purchase_orders ADD COLUMN ed_signed_by VARCHAR")
            print("   ✓ Added ed_signed_by column")
        
        if 'current_stage' not in existing_cols:
            conn.execute("ALTER TABLE purchase_orders ADD COLUMN current_stage VARCHAR DEFAULT 'Creation'")
            print("   ✓ Added current_stage column")
        
        print()
        
        conn.commit()
        print("✓ Phase 1 Schema Updates Complete!\n")
        print("Database is now ready for Phases 2-7 implementation.")

if __name__ == '__main__':
    try:
        phase_1_schema_updates()
    except Exception as e:
        print(f"✗ Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
