# 🚀 NGO Accounting System - Quick Start

## Current Status
✅ **Application Running Successfully**
- Server: http://localhost:8000
- Database: SQLite (ngo.db)
- All API endpoints tested and working

## Test Results
```
✓ Server health check - PASS
✓ Login authentication - PASS  
✓ Dashboard rendering - PASS
✓ Chart of accounts - PASS
✓ Database connectivity - PASS
✓ All routes accessible - PASS
```

## 📱 Access the Application

### Option 1: Web Browser
1. Open: **http://localhost:8000**
2. Login:
   - Username: `admin`
   - Password: `admin123`
   - Role: `admin` (or finance/audit)

### Option 2: API Testing
```bash
python test_api.py
```

## 📊 What You Can Do Now

### Dashboard
- View total budget summary
- See income vs expenses
- Track budget burn rate
- Monitor financial overview

### Chart of Accounts  
- View all accounts
- Add new main accounts
- Manage account hierarchy
- Track account codes

### Transaction Management
- Record income and expenses
- Apply WHT (Withholding Tax)
- Track project allocation
- Filter by date/project/account

### Procurement Module
- Create procurement requests
- Generate purchase orders
- Manage vendor information
- Track approval status

## 🗄️ Database Information

### SQLite Details
- File: `ngo.db`
- Backup: Copy `ngo.db` to new location
- Size: ~135 KB
- Perfect for: Teams up to 10 people

### Backup Instructions
```bash
# Manual backup
copy ngo.db ngo.db_backup_20260409.db

# Using application
python -c "from database_manager import db_manager; print(db_manager.create_backup())"
```

## 🔄 Moving to PostgreSQL

### When to Migrate
- When you have 5+ concurrent users
- For production deployment
- Need advanced backup tools
- Require more security features

### Migration Steps
1. Install PostgreSQL 16+
2. Run: `python setup_postgres.py`
3. Run: `python migrate_to_postgres.py`
4. Update `.env`: `USE_SQLITE=false`
5. Restart application

## 🐳 Docker Alternative (When Available)

Create `docker-compose.yml`:
```yaml
version: '3.8'
services:
  postgres:
    image: postgres:16
    environment:
      POSTGRES_DB: ngo_accounting
      POSTGRES_USER: ngo_user
      POSTGRES_PASSWORD: secure_password
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data

volumes:
  postgres_data:
```

Then:
```bash
docker-compose up -d
python setup_postgres.py
python migrate_to_postgres.py
```

## 🔐 Security Checklist

- [ ] Change default admin password
  ```python
  # Update password in database_manager.py or via admin panel
  ```

- [ ] Set up HTTPS for production
  - Use nginx/Apache reverse proxy
  - Get SSL certificate (Let's Encrypt free)

- [ ] Regular backups
  - Daily SQLite backup
  - Weekly full database export

- [ ] Access control
  - Create separate user accounts
  - Assign appropriate roles (admin/finance/audit)

- [ ] Environment variables
  - Keep `.env` out of version control
  - Use strong database passwords

## 📝 Common Tasks

### Add a New User Account
```python
from main import get_db, hash_password

with get_db() as conn:
    password_hash = hash_password("NewPassword123!")
    conn.execute(
        "INSERT INTO users (username, password, role, is_active) VALUES (?, ?, ?, ?)",
        ("newuser", password_hash, "finance", 1)
    )
    conn.commit()
```

### Create a Backup
```bash
python -c "from database_manager import db_manager; backup = db_manager.create_backup(); print(f'Backup created: {backup}')"
```

### Export Data
```python
from main import get_db
import json

with get_db() as conn:
    transactions = conn.execute("SELECT * FROM transactions").fetchall()
    data = [dict(row) for row in transactions]
    with open("transactions_export.json", "w") as f:
        json.dump(data, f, indent=2)
```

## 🆘 Troubleshooting

| Issue | Solution |
|-------|----------|
| Server won't start | Check port 8000 not in use: `netstat -ano \| findstr :8000` |
| Login fails | Verify admin user exists in ngo.db |
| Database error | Check ngo.db file permissions |
| Slow performance | Upgrade to PostgreSQL for better concurrency |
| Import error | Run: `pip install -r requirements.txt` |

## 📚 Documentation Files

- **DEPLOYMENT_GUIDE.md** - Full deployment instructions
- **POSTGRESQL_MIGRATION.md** - PostgreSQL setup and migration
- **main.py** - API endpoints documentation
- **database_manager.py** - Database abstraction layer details

## 🎯 Next Steps

1. **✅ Test the application** - Open http://localhost:8000
2. **📊 Add test data** - Create accounts and transactions
3. **👥 Add team members** - Create user accounts with appropriate roles
4. **🔄 Set up PostgreSQL** - When ready for production
5. **🔐 Configure security** - Change passwords and enable HTTPS
6. **📈 Start using features** - Explore all modules

## 📞 Support

For help:
1. Check the relevant documentation file
2. Run test suite: `python test_api.py`
3. Check application logs: `tail UROMI.log`
4. Review endpoint code in main.py

---
**System Status**: ✅ Operational and Ready
**Last Updated**: April 9, 2026
**Version**: 1.0-stable
