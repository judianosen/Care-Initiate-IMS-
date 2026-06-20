"""
Database Management System for NGO Accounting Application
Provides robust database operations, migrations, backups, and monitoring.
"""

import os
import sqlite3
import logging
from pathlib import Path
from datetime import datetime
from contextlib import contextmanager
from typing import Optional, Dict, List, Any
import json
import shutil
import hashlib

logger = logging.getLogger(__name__)

class DatabaseManager:
    """Robust database manager with connection pooling, migrations, and monitoring."""

    def __init__(self, db_path: str = "ngo.db", max_connections: int = 10):
        self.db_path = Path(db_path)
        self.max_connections = max_connections
        self._connection_pool = []
        self._pool_lock = None  # We'll use threading.Lock if needed

        # Ensure database directory exists
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        # Initialize database if it doesn't exist
        if not self.db_path.exists():
            logger.info(f"Creating new database at {self.db_path}")
            self._initialize_database()

        # Ensure audit and monitoring tables exist on all databases
        self._ensure_integrity_tables()

    @contextmanager
    def get_connection(self):
        """Get a database connection with automatic cleanup."""
        conn = None
        try:
            conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,
                timeout=30.0  # 30 second timeout
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")  # Enable foreign key constraints
            conn.execute("PRAGMA journal_mode = WAL")  # Write-Ahead Logging for better concurrency
            conn.execute("PRAGMA synchronous = NORMAL")  # Balance between safety and performance
            conn.execute("PRAGMA cache_size = 1000000")  # 1GB cache
            conn.execute("PRAGMA temp_store = memory")  # Store temp tables in memory
            yield conn
        except Exception as e:
            logger.error(f"Database connection error: {e}")
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                conn.close()

    def _initialize_database(self):
        """Initialize database with base schema."""
        with self.get_connection() as conn:
            # Create schema version table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT DEFAULT (datetime('now')),
                    description TEXT
                )
            """)

            # Create database health monitoring table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS db_health_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    check_time TEXT DEFAULT (datetime('now')),
                    check_type TEXT,
                    status TEXT,
                    details TEXT,
                    duration_ms INTEGER
                )
            """)

            # Create audit log table for manual and trigger-based audit events
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    table_name TEXT NOT NULL,
                    record_id INTEGER,
                    action TEXT CHECK(action IN ('INSERT', 'UPDATE', 'DELETE', 'BACKUP', 'RESTORE', 'OPTIMIZE', 'VALIDATE', 'MIGRATE')),
                    old_values TEXT,
                    new_values TEXT,
                    changed_by TEXT,
                    changed_at TEXT DEFAULT (datetime('now'))
                )
            """)

            conn.commit()

    def _ensure_integrity_tables(self):
        """Ensure audit and monitoring tables exist for existing databases."""
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT DEFAULT (datetime('now')),
                    description TEXT
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS db_health_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    check_time TEXT DEFAULT (datetime('now')),
                    check_type TEXT,
                    status TEXT,
                    details TEXT,
                    duration_ms INTEGER
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    table_name TEXT NOT NULL,
                    record_id INTEGER,
                    action TEXT CHECK(action IN ('INSERT', 'UPDATE', 'DELETE', 'BACKUP', 'RESTORE', 'OPTIMIZE', 'VALIDATE', 'MIGRATE')),
                    old_values TEXT,
                    new_values TEXT,
                    changed_by TEXT,
                    changed_at TEXT DEFAULT (datetime('now'))
                )
            """)
            conn.commit()

    def get_schema_version(self) -> int:
        """Get current database schema version."""
        with self.get_connection() as conn:
            # Create schema_version table if it doesn't exist
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT DEFAULT (datetime('now')),
                    description TEXT
                )
            """)
            conn.commit()
            
            result = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
            return result[0] if result and result[0] else 0

    def apply_migration(self, version: int, description: str, sql_script: str):
        """Apply a database migration."""
        try:
            with self.get_connection() as conn:
                # For migration v2, handle currency column additions carefully
                if version == 2:
                    # Check and add currency column to transactions
                    cursor = conn.execute("PRAGMA table_info(transactions)")
                    columns = {row[1] for row in cursor.fetchall()}
                    if 'currency' not in columns:
                        conn.execute("ALTER TABLE transactions ADD COLUMN currency TEXT DEFAULT 'USD'")

                    # Check and add currency column to budgets
                    cursor = conn.execute("PRAGMA table_info(budgets)")
                    columns = {row[1] for row in cursor.fetchall()}
                    if 'currency' not in columns:
                        conn.execute("ALTER TABLE budgets ADD COLUMN currency TEXT DEFAULT 'USD'")

                    # Reports table already has currency from base schema
                # For migration v3, only create indexes for existing tables
                elif version == 3:
                    # Check which tables exist and create indexes accordingly
                    cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
                    existing_tables = {row[0] for row in cursor.fetchall()}

                    if 'transactions' in existing_tables:
                        conn.execute("CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date)")
                        conn.execute("CREATE INDEX IF NOT EXISTS idx_transactions_project ON transactions(project)")
                        conn.execute("CREATE INDEX IF NOT EXISTS idx_transactions_type ON transactions(type)")

                    if 'budgets' in existing_tables:
                        conn.execute("CREATE INDEX IF NOT EXISTS idx_budgets_project ON budgets(project)")

                    if 'projects' in existing_tables:
                        conn.execute("CREATE INDEX IF NOT EXISTS idx_projects_name ON projects(project_name)")

                    if 'vendors' in existing_tables:
                        conn.execute("CREATE INDEX IF NOT EXISTS idx_vendors_name ON vendors(name)")

                    if 'employees' in existing_tables:
                        conn.execute("CREATE INDEX IF NOT EXISTS idx_employees_department ON employees(department)")

                # For migration v4, create audit triggers
                elif version == 4:
                    # Create audit_log table
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS audit_log (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            table_name TEXT NOT NULL,
                            record_id INTEGER,
                            action TEXT CHECK(action IN ('INSERT', 'UPDATE', 'DELETE')),
                            old_values TEXT,
                            new_values TEXT,
                            changed_by TEXT,
                            changed_at TEXT DEFAULT (datetime('now'))
                        )
                    """)

                    # Create triggers only if transactions table exists
                    cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='transactions'")
                    if cursor.fetchone():
                        # Create audit triggers for transactions
                        conn.execute("""
                            CREATE TRIGGER IF NOT EXISTS audit_transactions_insert
                            AFTER INSERT ON transactions
                            BEGIN
                                INSERT INTO audit_log (table_name, record_id, action, new_values, changed_at)
                                VALUES ('transactions', NEW.id, 'INSERT', json_object(
                                    'date', NEW.date,
                                    'description', NEW.description,
                                    'amount', NEW.amount,
                                    'type', NEW.type
                                ), datetime('now'));
                            END
                        """)

                        conn.execute("""
                            CREATE TRIGGER IF NOT EXISTS audit_transactions_update
                            AFTER UPDATE ON transactions
                            BEGIN
                                INSERT INTO audit_log (table_name, record_id, action, old_values, new_values, changed_at)
                                VALUES ('transactions', NEW.id, 'UPDATE',
                                    json_object(
                                        'date', OLD.date,
                                        'description', OLD.description,
                                        'amount', OLD.amount,
                                        'type', OLD.type
                                    ),
                                    json_object(
                                        'date', NEW.date,
                                        'description', NEW.description,
                                        'amount', NEW.amount,
                                        'type', NEW.type
                                    ),
                                    datetime('now')
                                );
                            END
                        """)

                        conn.execute("""
                            CREATE TRIGGER IF NOT EXISTS audit_transactions_delete
                            AFTER DELETE ON transactions
                            BEGIN
                                INSERT INTO audit_log (table_name, record_id, action, old_values, changed_at)
                                VALUES ('transactions', OLD.id, 'DELETE', json_object(
                                    'date', OLD.date,
                                    'description', OLD.description,
                                    'amount', OLD.amount,
                                    'type', OLD.type
                                ), datetime('now'));
                            END
                        """)

                # Execute generic migration SQL when no custom logic is required
                if version not in (2, 3, 4) and sql_script:
                    conn.executescript(sql_script)

                # Record migration
                conn.execute(
                    "INSERT INTO schema_version (version, description) VALUES (?, ?)",
                    (version, description)
                )

                conn.commit()
                logger.info(f"Applied migration v{version}: {description}")

        except Exception as e:
            logger.error(f"Migration v{version} failed: {e}")
            raise

    def _backup_directory(self) -> Path:
        """Return the backup directory path for this database."""
        backup_dir = self.db_path.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        return backup_dir

    def create_backup(self, backup_path: Optional[str] = None, actor: str = "system") -> str:
        """Create a database backup."""
        if backup_path is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = self._backup_directory() / f"{self.db_path.stem}_backup_{timestamp}.db"
        else:
            backup_path = Path(backup_path)
            if not backup_path.is_absolute():
                backup_path = self._backup_directory() / backup_path

        backup_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            # SQLite backup using VACUUM INTO (SQLite 3.27+)
            with self.get_connection() as conn:
                conn.execute(f"VACUUM INTO '{backup_path}'")

            # Calculate checksum
            with open(backup_path, 'rb') as f:
                checksum = hashlib.sha256(f.read()).hexdigest()

            # Create backup metadata
            metadata = {
                "original_db": str(self.db_path),
                "backup_time": datetime.now().isoformat(),
                "schema_version": self.get_schema_version(),
                "file_size": backup_path.stat().st_size,
                "checksum": checksum
            }

            metadata_path = backup_path.with_suffix('.json')
            with open(metadata_path, 'w') as f:
                json.dump(metadata, f, indent=2)

            logger.info(f"Database backup created: {backup_path}")
            self.log_audit_event(
                actor=actor,
                table_name="database",
                record_id=None,
                action="BACKUP",
                old_values=None,
                new_values={"backup_path": str(backup_path), "checksum": checksum}
            )
            return str(backup_path)

        except Exception as e:
            logger.error(f"Backup failed: {e}")
            if backup_path.exists():
                backup_path.unlink()  # Clean up failed backup
            raise

    def restore_backup(self, backup_path: str, create_backup: bool = True, actor: str = "system"):
        """Restore database from backup."""
        backup_path = Path(backup_path)
        if not backup_path.is_absolute():
            backup_path = self._backup_directory() / backup_path

        if not backup_path.exists():
            raise FileNotFoundError(f"Backup file not found: {backup_path}")

        # Load and validate metadata
        metadata_path = backup_path.with_suffix('.json')
        if metadata_path.exists():
            with open(metadata_path, 'r') as f:
                metadata = json.load(f)

            # Verify checksum
            with open(backup_path, 'rb') as f:
                actual_checksum = hashlib.sha256(f.read()).hexdigest()

            if actual_checksum != metadata.get('checksum'):
                raise ValueError("Backup file checksum mismatch - file may be corrupted")

        # Create safety backup if requested
        safety_backup = None
        if create_backup and self.db_path.exists():
            safety_backup = self.create_backup(f"{self.db_path.stem}_safety_backup.db")

        try:
            # Replace current database with backup
            if self.db_path.exists():
                self.db_path.unlink()

            shutil.copy2(backup_path, self.db_path)

            # Verify restoration
            restored_version = self.get_schema_version()
            logger.info(f"Database restored successfully. Schema version: {restored_version}")
            self.log_audit_event(
                actor=actor,
                table_name="database",
                record_id=None,
                action="RESTORE",
                old_values={"restored_from": str(backup_path)},
                new_values={"schema_version": restored_version}
            )

            # Clean up safety backup if restoration successful
            if safety_backup:
                Path(safety_backup).unlink()
                Path(safety_backup).with_suffix('.json').unlink()

        except Exception as e:
            # Restore safety backup if something went wrong
            if safety_backup:
                logger.warning("Restoration failed, attempting to restore safety backup")
                shutil.copy2(safety_backup, self.db_path)

            logger.error(f"Database restoration failed: {e}")
            raise

    def run_health_check(self) -> Dict[str, Any]:
        """Run comprehensive database health check."""
        start_time = datetime.now()
        results = {
            "timestamp": start_time.isoformat(),
            "checks": {},
            "overall_status": "healthy"
        }

        try:
            with self.get_connection() as conn:
                # Check 1: Database integrity
                integrity_result = conn.execute("PRAGMA integrity_check").fetchone()
                results["checks"]["integrity"] = {
                    "status": "healthy" if integrity_result[0] == "ok" else "error",
                    "details": integrity_result[0]
                }

                # Check 2: Foreign key constraints
                fk_result = conn.execute("PRAGMA foreign_key_check").fetchall()
                results["checks"]["foreign_keys"] = {
                    "status": "healthy" if not fk_result else "warning",
                    "violations": len(fk_result),
                    "details": fk_result[:5]  # First 5 violations
                }

                # Check 3: Database statistics
                stats = {}
                tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                for table in tables:
                    table_name = table[0]
                    count_result = conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()
                    stats[table_name] = count_result[0]

                results["checks"]["statistics"] = {
                    "status": "healthy",
                    "table_counts": stats
                }

                # Check 4: Database file size and fragmentation
                db_size = self.db_path.stat().st_size
                page_count = conn.execute("PRAGMA page_count").fetchone()[0]
                page_size = conn.execute("PRAGMA page_size").fetchone()[0]
                freelist_count = conn.execute("PRAGMA freelist_count").fetchone()[0]

                fragmentation = (freelist_count / page_count) * 100 if page_count > 0 else 0

                results["checks"]["storage"] = {
                    "status": "healthy" if fragmentation < 50 else "warning",
                    "file_size_mb": db_size / (1024 * 1024),
                    "fragmentation_percent": fragmentation,
                    "page_count": page_count,
                    "free_pages": freelist_count
                }

                # Check 5: Connection performance
                conn_test_start = datetime.now()
                conn.execute("SELECT 1").fetchone()
                conn_duration = (datetime.now() - conn_test_start).total_seconds() * 1000

                results["checks"]["performance"] = {
                    "status": "healthy" if conn_duration < 100 else "warning",
                    "connection_time_ms": conn_duration
                }

        except Exception as e:
            results["overall_status"] = "error"
            results["error"] = str(e)
            logger.error(f"Health check failed: {e}")

        # Determine overall status
        for check in results["checks"].values():
            if check["status"] == "error":
                results["overall_status"] = "error"
                break
            elif check["status"] == "warning" and results["overall_status"] == "healthy":
                results["overall_status"] = "warning"

        duration = (datetime.now() - start_time).total_seconds() * 1000
        results["duration_ms"] = duration

        # Log health check result
        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO db_health_log (check_type, status, details, duration_ms)
                VALUES (?, ?, ?, ?)
            """, ("comprehensive", results["overall_status"],
                  json.dumps(results["checks"]), int(duration)))

        return results

    def optimize_database(self, actor: str = "system") -> Dict[str, Any]:
        """Optimize database performance."""
        logger.info("Starting database optimization...")
        reindexed = 0

        with self.get_connection() as conn:
            # Analyze tables for query optimization
            conn.execute("ANALYZE")

            # Rebuild database to reduce fragmentation
            conn.execute("VACUUM")

            # Rebuild indexes
            indexes = conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
            for index in indexes:
                try:
                    conn.execute(f"REINDEX {index[0]}")
                    reindexed += 1
                except Exception as e:
                    logger.warning(f"Failed to reindex {index[0]}: {e}")

        result = {
            "analyzed": True,
            "vacuumed": True,
            "reindexed": reindexed
        }

        logger.info("Database optimization completed")
        self.log_audit_event(
            actor=actor,
            table_name="database",
            record_id=None,
            action="OPTIMIZE",
            old_values=None,
            new_values=result
        )
        return result

    def log_audit_event(
        self,
        actor: str,
        table_name: str,
        record_id: Optional[int],
        action: str,
        old_values: Optional[Dict[str, Any]] = None,
        new_values: Optional[Dict[str, Any]] = None,
    ):
        """Log an audit event to the audit_log table."""
        try:
            with self.get_connection() as conn:
                conn.execute("""
                    INSERT INTO audit_log (table_name, record_id, action, old_values, new_values, changed_by)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    table_name,
                    record_id,
                    action,
                    json.dumps(old_values) if old_values is not None else None,
                    json.dumps(new_values) if new_values is not None else None,
                    actor,
                ))
        except Exception as e:
            logger.warning(f"Failed to log audit event: {e}")

    def query_audit_log(self, limit: int = 100, table_name: Optional[str] = None, action: Optional[str] = None):
        """Query audit log entries."""
        query = "SELECT id, table_name, record_id, action, old_values, new_values, changed_by, changed_at FROM audit_log"
        conditions = []
        params = []

        if table_name:
            conditions.append("table_name = ?")
            params.append(table_name)
        if action:
            conditions.append("action = ?")
            params.append(action)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY changed_at DESC LIMIT ?"
        params.append(limit)

        with self.get_connection() as conn:
            rows = conn.execute(query, params).fetchall()

        return [
            {
                "id": row[0],
                "table_name": row[1],
                "record_id": row[2],
                "action": row[3],
                "old_values": json.loads(row[4]) if row[4] else None,
                "new_values": json.loads(row[5]) if row[5] else None,
                "changed_by": row[6],
                "changed_at": row[7],
            }
            for row in rows
        ]

    def list_backups(self):
        """List available database backup files and metadata."""
        backup_files = []
        directory = self._backup_directory()
        for file in sorted(directory.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if file.suffix == ".db" and self.db_path.stem in file.name and "_backup_" in file.name:
                if "_safety_backup" in file.name and file.name.endswith(".db"):
                    continue
                metadata_path = file.with_suffix('.json')
                metadata = {}
                if metadata_path.exists():
                    try:
                        with open(metadata_path, 'r') as f:
                            metadata = json.load(f)
                    except Exception:
                        metadata = {}
                backup_files.append({
                    "path": str(file),
                    "name": file.name,
                    "modified_at": datetime.fromtimestamp(file.stat().st_mtime).isoformat(),
                    "size_bytes": file.stat().st_size,
                    "metadata": metadata,
                })
        return backup_files

    def get_migration_status(self):
        """Return current migration version and pending migration definitions."""
        current_version = self.get_schema_version()
        migrations = [
            {"version": 1, "description": "Base NGO accounting schema", "pending": current_version < 1},
            {"version": 2, "description": "Add currency support to transactions, budgets, and reports", "pending": current_version < 2},
            {"version": 3, "description": "Add performance indexes for better query performance", "pending": current_version < 3},
            {"version": 4, "description": "Add audit triggers for data integrity", "pending": current_version < 4},
            {"version": 5, "description": "Add data validation and audit support", "pending": current_version < 5},
        ]
        return {
            "current_version": current_version,
            "migrations": migrations,
        }

    def apply_migrations(self, actor: str = "system"):
        """Apply all pending migrations."""
        previous_version = self.get_schema_version()
        migrate_database()
        current_version = self.get_schema_version()
        self.log_audit_event(
            actor=actor,
            table_name="database",
            record_id=None,
            action="MIGRATE",
            old_values={"previous_version": previous_version},
            new_values={"current_version": current_version},
        )

    def validate_database(self, actor: str = "system") -> Dict[str, Any]:
        """Validate common application data constraints not covered by SQLite schema."""
        issues = []

        def table_has_column(connection, table_name: str, column_name: str) -> bool:
            cursor = connection.execute(f"PRAGMA table_info({table_name})")
            return any(row[1] == column_name for row in cursor.fetchall())

        with self.get_connection() as conn:
            # Validate transactions
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='transactions'")
            if cursor.fetchone():
                invalid_transactions = conn.execute("""
                    SELECT id, date, description, amount, type
                    FROM transactions
                    WHERE amount < 0
                       OR description IS NULL
                       OR trim(description) = ''
                       OR date IS NULL
                       OR trim(date) = ''
                """).fetchall()
                for row in invalid_transactions:
                    issues.append({
                        "table": "transactions",
                        "record_id": row[0],
                        "issue": "invalid transaction entry",
                        "details": {
                            "date": row[1],
                            "description": row[2],
                            "amount": row[3],
                            "type": row[4],
                        }
                    })

            # Validate budgets
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='budgets'")
            if cursor.fetchone():
                budget_columns = [row[1] for row in conn.execute("PRAGMA table_info(budgets)").fetchall()]
                select_fields = ["id", "project", "total"]
                if "currency" in budget_columns:
                    select_fields.append("currency")
                invalid_budgets_query = f"SELECT {', '.join(select_fields)} FROM budgets WHERE total < 0 OR project IS NULL OR trim(project) = ''"
                invalid_budgets = conn.execute(invalid_budgets_query).fetchall()
                for row in invalid_budgets:
                    details = {"project": row[1], "total": row[2]}
                    if "currency" in budget_columns:
                        details["currency"] = row[3]
                    issues.append({
                        "table": "budgets",
                        "record_id": row[0],
                        "issue": "invalid budget entry",
                        "details": details
                    })

            # Validate projects
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='projects'")
            if cursor.fetchone():
                invalid_projects = conn.execute("""
                    SELECT id, project_name
                    FROM projects
                    WHERE project_name IS NULL
                       OR trim(project_name) = ''
                """).fetchall()
                for row in invalid_projects:
                    issues.append({
                        "table": "projects",
                        "record_id": row[0],
                        "issue": "invalid project entry",
                        "details": {
                            "project_name": row[1],
                        }
                    })

            # Validate users
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
            if cursor.fetchone():
                invalid_users = conn.execute("""
                    SELECT id, username, email
                    FROM users
                    WHERE username IS NULL
                       OR trim(username) = ''
                       OR email IS NULL
                       OR trim(email) = ''
                """).fetchall()
                for row in invalid_users:
                    issues.append({
                        "table": "users",
                        "record_id": row[0],
                        "issue": "invalid user entry",
                        "details": {
                            "username": row[1],
                            "email": row[2],
                        }
                    })

        result = {
            "timestamp": datetime.now().isoformat(),
            "issues": issues,
            "status": "healthy" if not issues else "issues_found",
            "issue_count": len(issues)
        }

        self.log_audit_event(
            actor=actor,
            table_name="database",
            record_id=None,
            action="VALIDATE",
            old_values=None,
            new_values={"issue_count": len(issues)}
        )

        return result

    def get_performance_stats(self) -> Dict[str, Any]:
        """Get database performance statistics."""
        stats = {}

        with self.get_connection() as conn:
            # Query execution statistics
            query_stats = conn.execute("""
                SELECT
                    type,
                    name,
                    sql
                FROM sqlite_master
                WHERE type IN ('table', 'index', 'view')
            """).fetchall()

            stats["schema_objects"] = len(query_stats)

            # Index usage statistics (if available)
            try:
                index_stats = conn.execute("SELECT * FROM sqlite_stat1").fetchall()
                stats["indexed_tables"] = len(index_stats)
            except:
                stats["indexed_tables"] = 0

            # Cache hit statistics
            cache_stats = conn.execute("PRAGMA cache_spill").fetchone()
            stats["cache_spills"] = cache_stats[0] if cache_stats else 0

        return stats

    def get_database_stats(self) -> Dict[str, Any]:
        """Get comprehensive database statistics."""
        stats = {
            "timestamp": datetime.now().isoformat(),
            "database_info": {},
            "table_stats": {},
            "performance": {},
            "storage": {}
        }

        with self.get_connection() as conn:
            # Database info
            db_size = self.db_path.stat().st_size
            stats["database_info"] = {
                "file_path": str(self.db_path),
                "file_size_mb": round(db_size / (1024 * 1024), 2),
                "schema_version": self.get_schema_version()
            }

            # Table statistics
            tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            for table in tables:
                table_name = table[0]
                try:
                    count_result = conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()
                    stats["table_stats"][table_name] = {
                        "row_count": count_result[0]
                    }
                except Exception as e:
                    stats["table_stats"][table_name] = {
                        "error": str(e)
                    }

            # Performance statistics
            stats["performance"] = self.get_performance_stats()

            # Storage statistics
            page_count = conn.execute("PRAGMA page_count").fetchone()[0]
            page_size = conn.execute("PRAGMA page_size").fetchone()[0]
            freelist_count = conn.execute("PRAGMA freelist_count").fetchone()[0]

            stats["storage"] = {
                "page_count": page_count,
                "page_size": page_size,
                "free_pages": freelist_count,
                "fragmentation_percent": round((freelist_count / page_count) * 100, 2) if page_count > 0 else 0
            }

        return stats

# Global database manager instance
db_manager = DatabaseManager()

# Migration functions
def migrate_database():
    """Apply all pending database migrations."""
    current_version = db_manager.get_schema_version()
    logger.info(f"Current database schema version: {current_version}")

    migrations = [
        # Migration v1: Base schema (already applied in main.py)
        (1, "Base NGO accounting schema", ""),

        # Migration v2: Add currency support
        (2, "Add currency support to transactions, budgets, and reports", """
            -- Add currency column to transactions if it doesn't exist
            PRAGMA table_info(transactions);
            -- Check if currency column exists in transactions
            -- This is handled by the ALTER TABLE statement below

            ALTER TABLE transactions ADD COLUMN currency TEXT DEFAULT 'USD';
            ALTER TABLE budgets ADD COLUMN currency TEXT DEFAULT 'USD';
            -- Reports table already has currency column from base schema
        """),

        # Migration v3: Add performance indexes
        (3, "Add performance indexes for better query performance", """
            CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date);
            CREATE INDEX IF NOT EXISTS idx_transactions_project ON transactions(project);
            CREATE INDEX IF NOT EXISTS idx_transactions_type ON transactions(type);
            CREATE INDEX IF NOT EXISTS idx_budgets_project ON budgets(project);
            CREATE INDEX IF NOT EXISTS idx_projects_name ON projects(project_name);
            CREATE INDEX IF NOT EXISTS idx_vendors_name ON vendors(name);
            CREATE INDEX IF NOT EXISTS idx_employees_department ON employees(department);
        """),

        # Migration v4: Add audit triggers
        (4, "Add audit triggers for data integrity", """
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                table_name TEXT NOT NULL,
                record_id INTEGER,
                action TEXT CHECK(action IN ('INSERT', 'UPDATE', 'DELETE')),
                old_values TEXT,
                new_values TEXT,
                changed_by TEXT,
                changed_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TRIGGER IF NOT EXISTS audit_transactions_insert
                AFTER INSERT ON transactions
                BEGIN
                    INSERT INTO audit_log (table_name, record_id, action, new_values, changed_at)
                    VALUES ('transactions', NEW.id, 'INSERT', json_object(
                        'date', NEW.date,
                        'description', NEW.description,
                        'amount', NEW.amount,
                        'type', NEW.type
                    ), datetime('now'));
                END;

            CREATE TRIGGER IF NOT EXISTS audit_transactions_update
                AFTER UPDATE ON transactions
                BEGIN
                    INSERT INTO audit_log (table_name, record_id, action, old_values, new_values, changed_at)
                    VALUES ('transactions', NEW.id, 'UPDATE',
                        json_object(
                            'date', OLD.date,
                            'description', OLD.description,
                            'amount', OLD.amount,
                            'type', OLD.type
                        ),
                        json_object(
                            'date', NEW.date,
                            'description', NEW.description,
                            'amount', NEW.amount,
                            'type', NEW.type
                        ),
                        datetime('now')
                    );
                END;
        """),

        # Migration v5: Add data validation support
        (5, "Add data validation support", """-- Validation is enforced by application-level checks and audit logging."""),
    ]

    for version, description, sql in migrations:
        if version > current_version:
            if sql.strip():  # Only apply if there's SQL to execute
                db_manager.apply_migration(version, description, sql)
            else:
                # Record version even if no SQL (for tracking)
                with db_manager.get_connection() as conn:
                    conn.execute(
                        "INSERT INTO schema_version (version, description) VALUES (?, ?)",
                        (version, description)
                    )

    logger.info(f"Database migration completed. Current version: {db_manager.get_schema_version()}")

# Utility functions for database maintenance
def backup_database(backup_dir: str = "backups") -> str:
    """Create a timestamped database backup."""
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / f"ngo_backup_{timestamp}.db"

    return db_manager.create_backup(str(backup_path))

def restore_database(backup_path: str):
    """Restore database from backup."""
    db_manager.restore_backup(backup_path)

def check_database_health() -> Dict[str, Any]:
    """Check database health and return status."""
    return db_manager.run_health_check()

def optimize_database():
    """Optimize database performance."""
    db_manager.optimize_database()

if __name__ == "__main__":
    # Command-line interface for database management
    import sys

    if len(sys.argv) < 2:
        print("Usage: python database_manager.py <command> [args...]")
        print("Commands:")
        print("  migrate          - Apply pending migrations")
        print("  backup           - Create database backup")
        print("  restore <file>   - Restore from backup")
        print("  health           - Run health check")
        print("  optimize         - Optimize database")
        print("  stats            - Show performance stats")
        sys.exit(1)

    command = sys.argv[1]

    try:
        if command == "migrate":
            migrate_database()
            print("Migration completed successfully")

        elif command == "backup":
            backup_path = backup_database()
            print(f"Backup created: {backup_path}")

        elif command == "restore":
            if len(sys.argv) < 3:
                print("Error: Please specify backup file path")
                sys.exit(1)
            restore_database(sys.argv[2])
            print("Database restored successfully")

        elif command == "health":
            health = check_database_health()
            print(f"Health Status: {health['overall_status']}")
            for check_name, check_data in health['checks'].items():
                print(f"  {check_name}: {check_data['status']}")

        elif command == "optimize":
            optimize_database()
            print("Database optimization completed")

        elif command == "stats":
            stats = db_manager.get_performance_stats()
            print("Database Performance Stats:")
            for key, value in stats.items():
                print(f"  {key}: {value}")

    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)