#!/usr/bin/env python3
"""Create missing goods_receipts table."""
import sys
sys.path.insert(0, 'C:/Users/Administrator/Desktop/ngo_accounting_v7')
from db_postgres import get_db

def create_goods_receipts_table():
    with get_db() as conn:
        # Create the table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS goods_receipts (
                id SERIAL PRIMARY KEY,
                purchase_order_id INTEGER NOT NULL REFERENCES purchase_orders(id) ON DELETE CASCADE,
                received_date TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                notes TEXT,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create index on purchase_order_id for faster lookups
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_goods_receipts_po_id 
            ON goods_receipts(purchase_order_id)
        """)
        
        conn.commit()
        print("✓ goods_receipts table created successfully")

if __name__ == '__main__':
    try:
        create_goods_receipts_table()
    except Exception as e:
        print(f"✗ Error: {e}", file=sys.stderr)
        sys.exit(1)
