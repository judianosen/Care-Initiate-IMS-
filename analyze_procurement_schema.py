#!/usr/bin/env python3
"""Analyze current procurement schema."""
import sys
sys.path.insert(0, 'C:/Users/Administrator/Desktop/ngo_accounting_v7')
from db_postgres import get_db

def analyze_schema():
    with get_db() as conn:
        # Get all procurement-related tables
        tables = ['procurement_requests', 'procurement_items', 'procurement_request_approvals', 
                  'quotations', 'quotation_items', 'rfqs', 'purchase_orders', 'purchase_order_items']
        
        for table in tables:
            print(f"\n{'='*60}")
            print(f"Table: {table}")
            print(f"{'='*60}")
            
            cols = conn.execute(f"""
                SELECT column_name, data_type, is_nullable, column_default
                FROM information_schema.columns
                WHERE table_name = '{table}'
                ORDER BY ordinal_position
            """).fetchall()
            
            for col in cols:
                null_str = "NULL" if col['is_nullable'] == 'YES' else "NOT NULL"
                default_str = f" DEFAULT {col['column_default']}" if col['column_default'] else ""
                print(f"  {col['column_name']:<25} {col['data_type']:<20} {null_str:<10}{default_str}")

if __name__ == '__main__':
    try:
        analyze_schema()
    except Exception as e:
        print(f"✗ Error: {e}", file=sys.stderr)
        sys.exit(1)
