# NGO Accounting System - Deployment Guide

## Current Status ✓
- **Database**: SQLite (fully functional)
- **Server**: FastAPI running on `http://0.0.0.0:8000`
- **Authentication**: Basic username/password with role-based access
- **Status**: Ready for testing and use

## Quick Start

### 1. Start the Application
```bash
cd c:\Users\Administrator\Desktop\ngo_accounting_v7
python main.py
```

The server will start on: **http://localhost:8000**

### 2. Login Credentials
- **Username**: admin
- **Password**: admin123
- **Role**: admin (or select finance/audit)

### 3. Access the Application
Open in your browser: http://localhost:8000

## Testing the Application

### Run the API Test Suite
```bash
python test_api.py
```

This will:
- Check server health
- Test login functionality
- Verify dashboard loads
- Test chart of accounts endpoints
- Validate database connectivity

### Manual Testing
1. Navigate to Dashboard - should show budget and transaction summary
2. Go to Chart of Accounts - should display accounts list
3. Add a new account - verify success/duplicate detection
4. Logout and verify redirect to login page

## Database Information

### SQLite (Current)
- **File**: `ngo.db` (in project root directory)
- **Size**: ~135 KB
- **Features**: 
  - Fast for single-user/small team
  - No server setup needed
  - Easy backup (just copy the file)

### Migration to PostgreSQL

#### Option 1: Manual PostgreSQL Installation
1. Download PostgreSQL 16+ from https://www.postgresql.org/download/windows/
2. Install with default settings
3. Run: `python setup_postgres.py`
4. Run: `python migrate_to_postgres.py`
5. Update `.env` file: `USE_SQLITE=false`
6. Restart the application

#### Option 2: PostgreSQL via Docker (Recommended)
```bash
# Docker Compose file is pre-configured (when Docker is available)
docker-compose up -d postgres

# Then run setup
python setup_postgres.py
python migrate_to_postgres.py
```

## File Structure

```
ngo_accounting_v7/
├── main.py                 # FastAPI application
├── database_manager.py     # Database abstraction layer
├── migrate_to_postgres.py  # Data migration script
├── setup_postgres.py       # PostgreSQL setup script
├── test_api.py            # API test suite
├── .env                   # Configuration (USE_SQLITE, DB credentials)
├── ngo.db                 # SQLite database file
├── templates/             # HTML templates
├── static/                # CSS, JS, images
└── POSTGRESQL_MIGRATION.md # Detailed PostgreSQL guide
```

## Features Tested & Working

✅ Server startup and health check
✅ User authentication (login/logout)
✅ Dashboard with budget and transaction overview
✅ Chart of Accounts (CRUD operations)
✅ Database connection and queries
✅ Role-based access control (admin, finance, audit)
✅ Error handling and validation

## Troubleshooting

### Server won't start
```bash
# Check if port 8000 is in use
netstat -ano | findstr :8000

# Kill existing process if needed
taskkill /PID <PID> /F
```

### Database errors
```bash
# Backup current database
copy ngo.db ngo.db.backup

# Reinitialize database (resets to fresh schema)
del ngo.db
python main.py
```

### Login issues
- Ensure `.env` file exists in project root
- Default credentials: admin / admin123
- Check user table in database

## Performance Considerations

### SQLite (Current)
- Best for: Single user, development, small teams
- Limitations: One writer at a time
- Backup: Simple file copy

### PostgreSQL (Recommended for production)
- Best for: Multiple concurrent users, production use
- Features: 
  - ACID transactions
  - Better concurrency
  - Advanced query optimization
  - Professional backup tools
- Migration: Use provided `migrate_to_postgres.py` script

## Security Notes

1. **Default Credentials**: Change admin password immediately in production
2. **HTTPS**: Add SSL/TLS in production
3. **Database Backups**: Regularly backup your data
4. **Environment Variables**: Use `.env` for sensitive configuration

## Next Steps

1. ✅ **Test the application** - Run `python test_api.py`
2. ✅ **Explore features** - Navigate the dashboard and accounts
3. 🔄 **Set up PostgreSQL** - Follow migration guide when ready
4. 📊 **Input data** - Start entering transactions and budgets
5. 🔐 **Configure security** - Change default passwords and set up HTTPS

## Support

For issues or questions:
- Check the POSTGRESQL_MIGRATION.md for database-specific help
- Review main.py for API endpoint documentation
- Check test_api.py for endpoint testing examples

---
**Last Updated**: April 9, 2026
**Version**: 1.0
**Database**: SQLite (Ready for PostgreSQL migration)
