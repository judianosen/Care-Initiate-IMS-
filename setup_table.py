import sys
sys.path.insert(0, 'C:/Users/Administrator/Desktop/ngo_accounting_v7')
from db_postgres import get_db

with get_db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS goods_receipts (
            id SERIAL PRIMARY KEY,
            purchase_order_id INTEGER NOT NULL REFERENCES purchase_orders(id),
            received_date TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            notes TEXT,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_goods_receipts_po_id 
        ON goods_receipts(purchase_order_id)
    """)
    conn.commit()
    print("Table created")
