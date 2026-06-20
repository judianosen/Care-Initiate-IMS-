import sqlite3

def migrate_timesheets():
    conn = sqlite3.connect('ngo_accounting.db')
    c = conn.cursor()

    # Check if UNIQUE constraint exists
    c.execute("PRAGMA index_list(timesheets)")
    indexes = c.fetchall()
    print("Current indexes on timesheets table:")
    for index in indexes:
        print(index)

    # Check table structure
    c.execute("PRAGMA table_info(timesheets)")
    columns = c.fetchall()
    print("\nTimesheets table structure:")
    for col in columns:
        print(col)

    # Check if UNIQUE constraint exists by looking at the CREATE statement
    c.execute('SELECT sql FROM sqlite_master WHERE type="table" AND name="timesheets"')
    result = c.fetchone()
    if result and 'UNIQUE' in result[0]:
        print("\nUNIQUE constraint found in CREATE statement. Migrating...")

        # Create new table without UNIQUE constraint
        c.execute("""
        CREATE TABLE timesheets_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT NOT NULL,
            work_date TEXT NOT NULL,
            hours_worked REAL DEFAULT 8,
            is_present INTEGER DEFAULT 1,
            project TEXT,
            task_description TEXT,
            status TEXT DEFAULT 'pending',
            approved_by TEXT,
            approved_at TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (employee_id) REFERENCES employees(employee_id) ON DELETE CASCADE
        )
        """)

        # Copy data
        c.execute("INSERT INTO timesheets_new SELECT * FROM timesheets")

        # Drop old table and rename new one
        c.execute("DROP TABLE timesheets")
        c.execute("ALTER TABLE timesheets_new RENAME TO timesheets")

        print("Migration completed successfully!")
    else:
        print("\nNo UNIQUE constraint found. Migration not needed.")

    conn.commit()
    conn.close()

if __name__ == "__main__":
    migrate_timesheets()