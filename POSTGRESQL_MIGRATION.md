# PostgreSQL Migration Guide

This guide will help you migrate the NGO Accounting system from SQLite to PostgreSQL.

## Prerequisites

1. **PostgreSQL Server**: Install PostgreSQL on your system
   - Windows: Download from https://www.postgresql.org/download/windows/
   - Linux: `sudo apt install postgresql postgresql-contrib`
   - macOS: `brew install postgresql`

2. **Python Dependencies**: Install required packages
   ```bash
   pip install -r requirements.txt
   ```

3. **Backup Your Data**: Before starting, backup your existing SQLite database
   ```bash
   cp ngo.db ngo_backup.db
   ```

## Step 1: Set Up PostgreSQL Database

If you are using Supabase instead of a local PostgreSQL server:
- Create a Supabase project at https://app.supabase.com/
- Open the project settings and copy the `DATABASE_URL`
- Update your `.env` file with the Supabase connection string
- Set `USE_SQLITE=false`
- Optionally set `DB_SSLMODE=require` if your Supabase URL does not already include SSL mode

For a local PostgreSQL server, run the setup script to create the database and user:

```bash
python setup_postgres.py
```

This script will:
- Create a PostgreSQL database (`ngo_accounting`)
- Create a database user with proper permissions
- Update your `.env` file with connection details

## Step 2: Migrate Data from SQLite to PostgreSQL

Run the migration script:

```bash
python migrate_to_postgres.py
```

This script will:
- Connect to both SQLite and PostgreSQL databases
- Migrate all tables and data
- Handle data type conversions
- Preserve all your existing data

## Step 3: Switch to PostgreSQL

Update your environment configuration:

1. Open `.env` file
2. Ensure `USE_SQLITE=false`
3. Verify PostgreSQL connection details

## Step 4: Start the Application

```bash
python main.py
```

The application will now use PostgreSQL instead of SQLite.

## Troubleshooting

### Connection Issues

If you get connection errors:
1. Ensure PostgreSQL service is running
2. Check that the database and user were created
3. Verify connection details in `.env`

### Migration Errors

If migration fails:
1. Check that SQLite database exists (`ngo.db`)
2. Ensure PostgreSQL user has proper permissions
3. Check PostgreSQL server logs for errors

### Rollback to SQLite

To rollback to SQLite:
1. Edit `.env` file: `USE_SQLITE=true`
2. Restart the application

## Database Differences

### PostgreSQL Features Now Available

- **Better Concurrency**: Multiple users can access the database simultaneously
- **Advanced Queries**: Full SQL standard support
- **Data Integrity**: Foreign key constraints, triggers
- **Performance**: Better for large datasets
- **Backup/Restore**: pg_dump and pg_restore tools
- **Monitoring**: Built-in statistics and monitoring

### Schema Changes

- `SERIAL` instead of `AUTOINCREMENT` for auto-incrementing IDs
- `DECIMAL(15,2)` for precise monetary calculations
- `TIMESTAMP` for date/time fields
- `BOOLEAN` for true/false values
- Proper foreign key relationships

## Performance Benefits

- **Concurrent Access**: Multiple users can work simultaneously
- **Query Optimization**: PostgreSQL query planner
- **Indexing**: Advanced indexing strategies
- **Connection Pooling**: Better resource management

## Maintenance

### Backup PostgreSQL Database

```bash
# Using the application
# Go to Database > Backup in the web interface

# Or manually
pg_dump -U ngo_user -h localhost ngo_accounting > backup.sql
```

### Restore PostgreSQL Database

```bash
psql -U ngo_user -h localhost ngo_accounting < backup.sql
```

## Support

If you encounter issues:
1. Check the application logs
2. Verify PostgreSQL server logs
3. Ensure all dependencies are installed
4. Test database connections manually