import psycopg2
import csv
import os
from psycopg2.extras import execute_values

# Use DIRECT_URL for migrations
DIRECT_URL = os.getenv(
    "DIRECT_URL",
    "postgresql://postgres.qlwpckqzsispkjmcjzyj:[YOUR-PASSWORD]@aws-0-eu-west-1.pooler.supabase.com:5432/postgres",
)

IMPORT_DIR = os.getenv("EXPORT_DIR", "sqlite_exports")

TABLES = [
    "users",
    "employees",
    "transactions",
    "vendors",
    "chart_of_accounts",
    "subaccounts",
    "budgets",
    "rfqs",
    "procurement_requests",
    "purchase_orders",
    "invoices",
    "payments",
]


def clean_value(value):
    """
    Convert problematic SQLite/CSV values to PostgreSQL-friendly values.
    """
    if value is None:
        return None

    value = str(value).strip()

    if value == "":
        return None

    if value.lower() in ("none", "null", "nil"):
        return None

    return value


def get_table_metadata(conn, table):
    """Return dict of column metadata from information_schema for the public schema."""
    q = """
        SELECT column_name, is_nullable, column_default, is_identity, is_generated, data_type
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s
        ORDER BY ordinal_position
    """
    with conn.cursor() as cur:
        cur.execute(q, (table,))
        rows = cur.fetchall()
    meta = {}
    for col_name, is_nullable, column_default, is_identity, is_generated, data_type in rows:
        meta[col_name] = {
            'is_nullable': is_nullable,
            'column_default': column_default,
            'is_identity': is_identity,
            'is_generated': is_generated,
            'data_type': data_type,
        }
    return meta


def import_csv_to_postgres(table, conn):
    csv_path = os.path.join(IMPORT_DIR, f"{table}.csv")

    if not os.path.exists(csv_path):
        print(f"CSV not found for {table}, skipping.")
        return

    print(f"\nImporting {table}...")

    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        try:
            columns = next(reader)
        except StopIteration:
            print(f"{table}: Empty CSV file.")
            return

        rows = []
        for row in reader:
            cleaned_row = [clean_value(col) for col in row]
            rows.append(cleaned_row)

        if not rows:
            print(f"No data found in {csv_path}")
            return

    # Skip importing chart_of_accounts as requested
    if table == "chart_of_accounts":
        print("Skipping import for chart_of_accounts as requested.")
        return

    # Load table metadata from DB
    meta = get_table_metadata(conn, table)

    # Original CSV columns
    orig_cols = list(columns)

    # Transform CSV column names for mapping purposes
    transformed_cols = list(orig_cols)
    if table == "transactions" and "date" in transformed_cols:
        i = transformed_cols.index("date")
        transformed_cols[i] = "transaction_date"
    # Map type → transaction_type for transactions
    if table == "transactions" and "type" in transformed_cols:
        i = transformed_cols.index("type")
        transformed_cols[i] = "transaction_type"

    # For purchase_orders, mark total_amount for skipping (don't pop, just mark)
    cols_to_skip = set()
    if table == 'purchase_orders' and 'total_amount' in transformed_cols:
        cols_to_skip.add('total_amount')

    # Remove columns that are generated/identity or not present in DB
    writable_cols = []
    for c in transformed_cols:
        if c in cols_to_skip:
            continue
        info = meta.get(c)
        if not info:
            # column not in DB, skip it
            continue
        # skip generated or identity columns
        if info.get('is_generated') and info.get('is_generated') != 'NEVER':
            continue
        if info.get('is_identity') and info.get('is_identity') == 'YES':
            continue
        writable_cols.append(c)

    # Also add NOT NULL columns from the database that aren't in the CSV (for defaults)
    for col_name, col_info in meta.items():
        if col_name not in writable_cols:
            # Skip if it's generated or identity
            if col_info.get('is_generated') and col_info.get('is_generated') != 'NEVER':
                continue
            if col_info.get('is_identity') and col_info.get('is_identity') == 'YES':
                continue
            # If column is NOT NULL, we should try to fill it with a default
            if col_info.get('is_nullable') == 'NO':
                writable_cols.append(col_name)

    if not writable_cols:
        print(f"No writable columns for {table}, skipping.")
        return

    # Build row values matching writable_cols by mapping from transformed_cols
    col_index_map = {c: idx for idx, c in enumerate(transformed_cols)}

    new_rows = []
    po_counter = 1
    from datetime import datetime
    for r in rows:
        new_row = []
        for c in writable_cols:
            idx = col_index_map.get(c)
            val = None
            if idx is not None and idx < len(r):
                val = r[idx]
            # If column is NOT NULL and value is None, fill sensible defaults
            col_meta = meta.get(c, {})
            is_nullable = col_meta.get('is_nullable')
            data_type = (col_meta.get('data_type') or '').lower()
            if val is None and is_nullable == 'NO':
                # table-specific defaults
                if table == 'rfqs' and c == 'title':
                    val = 'Untitled RFQ'
                elif table == 'purchase_orders' and c == 'po_number':
                    val = f'PO-SAMPLE-{po_counter}'
                    po_counter += 1
                elif table == 'purchase_orders' and c == 'approval_status':
                    val = 'Pending'
                elif table == 'purchase_orders' and c == 'currency':
                    val = 'NGN'
                elif table == 'transactions' and c == 'description':
                    val = 'Imported Transaction'
                elif table == 'procurement_requests' and c == 'priority':
                    val = 'Normal'
                elif data_type == 'boolean':
                    val = True
                elif data_type in ('integer','bigint','smallint','numeric','real','double precision','decimal'):
                    val = 0
                elif data_type in ('date',):
                    val = datetime.now().strftime('%Y-%m-%d')
                elif data_type in ('timestamp without time zone','timestamp with time zone','timestamp'):
                    val = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                else:
                    # generic fallback for text-like columns
                    val = 'UNKNOWN'
            # Normalize specific values
            elif val is not None and table == 'procurement_requests' and c == 'status':
                # Normalize status: 'rfqs sent' -> 'RFQs Sent'
                if isinstance(val, str):
                    val_lower = val.lower().strip()
                    if val_lower == 'rfqs sent':
                        val = 'RFQs Sent'
            new_row.append(val)
        new_rows.append(new_row)

    insert_sql = f"""
        INSERT INTO {table}
        ({', '.join(writable_cols)})
        VALUES %s
        ON CONFLICT DO NOTHING
    """

    with conn.cursor() as cur:
        execute_values(cur, insert_sql, new_rows, page_size=100)

    conn.commit()
    print(f"Imported {len(new_rows)} rows into {table}")

def main():
    try:
        conn = psycopg2.connect(DIRECT_URL)
        print("Connected to PostgreSQL/Supabase successfully.\n")

        for table in TABLES:
            try:
                import_csv_to_postgres(table, conn)
            except Exception as e:
                conn.rollback()
                print(f"\nError importing {table}:")
                print(e)

        conn.close()
        print("\nMigration completed.")

    except Exception as e:
        print("\nDatabase connection failed:")
        print(e)


if __name__ == "__main__":
    main()