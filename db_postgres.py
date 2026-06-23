import os
import re
import sqlite3
import psycopg2
from pathlib import Path
from collections.abc import MutableMapping
from psycopg2.extras import RealDictCursor
import traceback

print("DIRECT_URL =", os.getenv("DIRECT_URL"))
print("DATABASE_URL =", os.getenv("DATABASE_URL"))

# Use the full DIRECT_URL for connection
DIRECT_URL = os.getenv("DIRECT_URL")

if not DIRECT_URL:
    raise RuntimeError("DIRECT_URL environment variable not set")

SCRIPT_DIR = Path(__file__).resolve().parent
SQLITE_DB_CANDIDATES = [
    os.getenv('SQLITE_DB_FILE'),
    os.getenv('DB_FILE'),
    str(SCRIPT_DIR / 'database.db'),
    str(SCRIPT_DIR / 'ngo.db'),
    str(SCRIPT_DIR / 'uromi.db'),
    str(SCRIPT_DIR / 'ngo_accounting.db'),
]
SQLITE_DB_CANDIDATES = [p for p in SQLITE_DB_CANDIDATES if p]


class RowWrapper(MutableMapping):
    def __init__(self, row):
        self._row = row or {}
        if isinstance(self._row, dict):
            self._values = list(self._row.values())
        else:
            self._values = list(self._row)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return self._row[key]

    def __iter__(self):
        return iter(self._row)

    def __len__(self):
        return len(self._row)

    def __contains__(self, item):
        return item in self._row

    def __setitem__(self, key, value):
        raise TypeError('RowWrapper does not support item assignment')

    def __delitem__(self, key):
        raise TypeError('RowWrapper does not support item deletion')

    def get(self, key, default=None):
        if isinstance(key, int):
            if 0 <= key < len(self._values):
                return self._values[key]
            return default
        return self._row.get(key, default)

    def items(self):
        return self._row.items()

    def keys(self):
        return self._row.keys()

    def values(self):
        return self._row.values()

    def __repr__(self):
        return repr(self._row)


class TranslatingCursor:
    """Wrapper around a psycopg2 cursor that translates SQLite syntax to Postgres."""
    def __init__(self, psycopg2_cursor, translator):
        self._cursor = psycopg2_cursor
        self._translator = translator
    
    def execute(self, query, params=None):
        query = self._translator(query)
        if params is None:
            self._cursor.execute(query)
        else:
            self._cursor.execute(query, params)
        return self

    def executemany(self, query, params_seq=None):
        query = self._translator(query)
        if params_seq is None:
            self._cursor.executemany(query)
        else:
            self._cursor.executemany(query, params_seq)
        return self

    def fetchone(self):
        row = self._cursor.fetchone()
        return RowWrapper(row) if row is not None else None
    
    def fetchall(self):
        rows = self._cursor.fetchall()
        return [RowWrapper(row) for row in rows] if rows is not None else []
    
    def fetchmany(self, size=None):
        rows = self._cursor.fetchmany(size)
        return [RowWrapper(row) for row in rows] if rows is not None else []
    
    def __enter__(self):
        return self
    
    def __exit__(self, *args):
        pass
    
    @property
    def description(self):
        return self._cursor.description
    
    def __getattr__(self, name):
        return getattr(self._cursor, name)


class PGConnectionWrapper:
    def __init__(self, dsn):
        self.conn = psycopg2.connect(dsn)
        self.conn.autocommit = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type:
            self.conn.rollback()
        else:
            self.conn.commit()
        self.conn.close()

    def cursor(self):
        raw_cursor = self.conn.cursor(cursor_factory=RealDictCursor)
        return TranslatingCursor(raw_cursor, self._translate_query)

    def _translate_query(self, query: str) -> str:
        if not isinstance(query, str):
            return query

        translated = query
        # Translate SQLite's GROUP_CONCAT to Postgres STRING_AGG when possible
        # GROUP_CONCAT(expr, sep) -> STRING_AGG(expr, sep)
        try:
            translated = re.sub(r"GROUP_CONCAT\(([^,\)]+),\s*([^\)]+)\)", r"STRING_AGG(\1, \2)", translated, flags=re.IGNORECASE)
        except Exception:
            pass
        translated = translated.replace("?", "%s")
        translated = translated.replace("datetime('now')", "NOW()")
        translated = translated.replace("datetime(\'now\')", "NOW()")
        translated = translated.replace("CURRENT_TIMESTAMP", "CURRENT_TIMESTAMP")
        translated = translated.replace("SELECT last_insert_rowid() as id", "SELECT LASTVAL() AS id")
        
        # Convert SQLite IFNULL to PostgreSQL COALESCE
        translated = re.sub(r'IFNULL\s*\(', 'COALESCE(', translated, flags=re.IGNORECASE)

        # Convert SQLite's "INSERT OR IGNORE" to Postgres "INSERT ... ON CONFLICT DO NOTHING"
        # Normalize the keyword first.
        translated = re.sub(r'INSERT\s+OR\s+IGNORE\s+INTO', 'INSERT INTO', translated, flags=re.IGNORECASE)
        # Only append ON CONFLICT DO NOTHING for simple INSERT ... VALUES(...) statements
        # and when there's no RETURNING clause or other trailing clauses that would make the SQL invalid.
        def _append_on_conflict(match):
            stmt = match.group(0)
            # don't modify if RETURNING is present
            if re.search(r"\bRETURNING\b", stmt, flags=re.IGNORECASE):
                return stmt
            # also avoid double-appending if ON CONFLICT already exists
            if re.search(r"\bON\s+CONFLICT\b", stmt, flags=re.IGNORECASE):
                return stmt
            return stmt + " ON CONFLICT DO NOTHING"

        translated = re.sub(
            r"INSERT\s+INTO\s+[A-Za-z0-9_\.\"]+\s*\([^\)]*\)\s*VALUES\s*\([^\)]*\)",
            _append_on_conflict,
            translated,
            flags=re.IGNORECASE,
        )

        if "PRAGMA table_info(" in translated:
            table_name = re.search(r"PRAGMA table_info\(([^\)]+)\)", translated)
            if table_name:
                table_name = table_name.group(1).strip(" \"'`")
                translated = (
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = %s AND table_schema = current_schema()"
                )
                translated = translated.replace("%s", f"'{table_name}'", 1)

        if "sqlite_master" in translated and "type='table'" in translated:
            translated = re.sub(
                r"SELECT\s+name\s+FROM\s+sqlite_master\s+WHERE\s+type='table'\s+AND\s+name=\?",
                "SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = %s",
                translated,
                flags=re.IGNORECASE
            )

        translated = re.sub(
            r"strftime\('%Y-%m',\s*([^\)]+)\)",
            r"to_char(\1, 'YYYY-MM')",
            translated,
            flags=re.IGNORECASE
        )
        translated = re.sub(
            r"strftime\('%Y',\s*([^\)]+)\)",
            r"to_char(\1, 'YYYY')",
            translated,
            flags=re.IGNORECASE
        )
        translated = re.sub(
            r"strftime\('%m',\s*([^\)]+)\)",
            r"to_char(\1, 'MM')",
            translated,
            flags=re.IGNORECASE
        )

        # Ensure comparisons against employee_id are safe when column is numeric in upstream DBs
        # Only convert patterns like "WHERE employee_id = %s" or "AND pd.employee_id = %s"
        # but avoid converting occurrences inside a SET clause (e.g. UPDATE ... SET employee_id = %s)
        emp_pattern = re.compile(r"(\b[\w_]+\.)?employee_id\s*=\s*%s", flags=re.IGNORECASE)

        def _conditional_cast(text):
            # Build a new string, replacing only matches that are not in a preceding SET clause
            out = []
            last_idx = 0
            for m in emp_pattern.finditer(text):
                start, end = m.start(), m.end()
                # find nearest preceding 'SET' and 'WHERE' (case-insensitive)
                prefix_up_to_match = text[:start].lower()
                last_set = prefix_up_to_match.rfind(' set ')
                last_where = prefix_up_to_match.rfind(' where ')
                # If last SET is after last WHERE, the match is likely inside SET clause -> skip
                if last_set != -1 and last_set > last_where:
                    out.append(text[last_idx:end])
                    last_idx = end
                    continue
                # Otherwise perform cast replacement
                prefix = m.group(1) or ''
                replacement = f"CAST({prefix}employee_id AS TEXT) = %s"
                out.append(text[last_idx:start])
                out.append(replacement)
                last_idx = end
            out.append(text[last_idx:])
            return ''.join(out)

        translated = _conditional_cast(translated)

        # Normalize common boolean integer patterns to proper Postgres boolean literals
        # Handle full COALESCE(...)=1 patterns first
        translated = re.sub(r"COALESCE\s*\(\s*is_active\s*,\s*1\s*\)\s*=\s*1", "COALESCE(is_active, TRUE) = TRUE", translated, flags=re.IGNORECASE)
        translated = re.sub(r"COALESCE\s*\(\s*is_active\s*,\s*1\s*\)\s*=\s*0", "COALESCE(is_active, TRUE) = FALSE", translated, flags=re.IGNORECASE)
        translated = re.sub(r"COALESCE\s*\(\s*is_active\s*,\s*0\s*\)\s*=\s*1", "COALESCE(is_active, FALSE) = TRUE", translated, flags=re.IGNORECASE)
        translated = re.sub(r"COALESCE\s*\(\s*is_active\s*,\s*0\s*\)\s*=\s*0", "COALESCE(is_active, FALSE) = FALSE", translated, flags=re.IGNORECASE)

        # Then simpler patterns
        translated = re.sub(r"is_active\s*=\s*1", "is_active = TRUE", translated, flags=re.IGNORECASE)
        translated = re.sub(r"is_active\s*=\s*0", "is_active = FALSE", translated, flags=re.IGNORECASE)
        translated = re.sub(r"COALESCE\s*\(\s*is_active\s*,\s*1\s*\)", "COALESCE(is_active, TRUE)", translated, flags=re.IGNORECASE)
        translated = re.sub(r"COALESCE\s*\(\s*is_active\s*,\s*0\s*\)", "COALESCE(is_active, FALSE)", translated, flags=re.IGNORECASE)

        return translated

    def _extract_table_from_error(self, error_msg: str) -> str:
        # Try to extract the missing table name from common Postgres and SQLite messages
        m = re.search(r"relation \"([^\"]+)\" does not exist", error_msg)
        if m:
            return m.group(1)
        m = re.search(r"no such table: ([\w_]+)", error_msg)
        if m:
            return m.group(1)
        # Fallback: try to find FROM or INTO in the last executed query snippet
        m = re.search(r"FROM\s+([A-Za-z0-9_]+)", error_msg, flags=re.IGNORECASE)
        if m:
            return m.group(1)
        m = re.search(r"INTO\s+([A-Za-z0-9_]+)", error_msg, flags=re.IGNORECASE)
        if m:
            return m.group(1)
        return None

    def _try_create_table_from_main(self, conn, table_name: str) -> bool:
        # Try quick built-in fallbacks for common tables to avoid parsing errors
        try:
            tbl = table_name.lower()
            if tbl == 'loans':
                sql = '''
                CREATE TABLE IF NOT EXISTS loans (
                    id SERIAL PRIMARY KEY,
                    employee_id VARCHAR(100),
                    balance DECIMAL(12,2) DEFAULT 0,
                    monthly_repayment DECIMAL(12,2) DEFAULT 0,
                    is_active BOOLEAN DEFAULT TRUE,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
                '''
                conn.execute(sql)
                return True
            if tbl == 'salary_scales':
                sql = '''
                CREATE TABLE IF NOT EXISTS salary_scales (
                    id SERIAL PRIMARY KEY,
                    grade_level VARCHAR(50),
                    step VARCHAR(50),
                    basic_salary DECIMAL(12,2) DEFAULT 0,
                    housing_allowance DECIMAL(12,2) DEFAULT 0,
                    transport_allowance DECIMAL(12,2) DEFAULT 0,
                    utility_allowance DECIMAL(12,2) DEFAULT 0,
                    medical_allowance DECIMAL(12,2) DEFAULT 0,
                    other_allowances DECIMAL(12,2) DEFAULT 0,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
                '''
                conn.execute(sql)
                return True
        except Exception:
            # ignore fallback generation errors and try to parse main.py next
            pass

        # Search main.py for a CREATE TABLE IF NOT EXISTS <table_name> block and execute it
        try:
            main_path = Path(__file__).resolve().parent / 'main.py'
            if not main_path.exists():
                return False
            text = main_path.read_text(encoding='utf-8', errors='ignore')
            # locate the CREATE TABLE for this table
            idx = text.lower().find(f"create table if not exists {table_name.lower()}")
            if idx == -1:
                return False
            # find the start of the triple-quoted string containing the CREATE statement
            start_q = text.rfind('"""', 0, idx)
            if start_q == -1:
                start_q = text.rfind("'''", 0, idx)
            if start_q == -1:
                return False
            end_q = text.find('"""', idx)
            if end_q == -1:
                end_q = text.find("'''", idx)
            if end_q == -1:
                return False
            # extract SQL
            sql = text[start_q+3:end_q]
            if table_name.lower() not in sql.lower():
                return False
            # execute SQL (translated)
            conn.execute(sql)
            return True
        except Exception:
            traceback.print_exc()
            return False

    def execute(self, query, params=None):
        cur = self.cursor()
        try:
            # Let TranslatingCursor perform translation to avoid double-translation
            if params is None:
                cur.execute(query)
            else:
                cur.execute(query, params)
            return cur
        except Exception as e:
            # Attempt to auto-create missing table if the error indicates so, then retry once
            err_msg = str(e)
            table = self._extract_table_from_error(err_msg)
            if table:
                try:
                    created = self._try_create_table_from_main(self, table)
                    if created:
                        # retry
                        if params is None:
                            cur.execute(translated_query)
                        else:
                            cur.execute(translated_query, params)
                        return cur
                except Exception:
                    pass
            raise

    def executemany(self, query, params_seq=None):
        query = self._translate_query(query)
        cur = self.cursor()
        if params_seq is None:
            cur.executemany(query)
        else:
            cur.executemany(query, params_seq)
        return cur

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        self.conn.close()


class SQLiteConnectionWrapper:
    backend_type = 'sqlite'

    def __init__(self, db_file):
        self.conn = sqlite3.connect(db_file, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type:
            self.conn.rollback()
        else:
            self.conn.commit()
        self.conn.close()

    def cursor(self):
        raw_cursor = self.conn.cursor()
        return TranslatingCursor(raw_cursor, self._translate_query)

    def _translate_query(self, query: str) -> str:
        if not isinstance(query, str):
            return query

        translated = query
        translated = translated.replace('%s', '?')
        translated = re.sub(r"\bNOW\(\)", 'CURRENT_TIMESTAMP', translated, flags=re.IGNORECASE)
        translated = re.sub(r"\bTRUE\b", '1', translated, flags=re.IGNORECASE)
        translated = re.sub(r"\bFALSE\b", '0', translated, flags=re.IGNORECASE)
        translated = re.sub(r"\bSERIAL\b", 'INTEGER', translated, flags=re.IGNORECASE)
        translated = re.sub(r"\bVARCHAR\([^\)]*\)", 'TEXT', translated, flags=re.IGNORECASE)
        translated = re.sub(r"\bDECIMAL\([^\)]*\)", 'REAL', translated, flags=re.IGNORECASE)
        translated = re.sub(r"\bTIMESTAMP WITH TIME ZONE\b", 'TEXT', translated, flags=re.IGNORECASE)
        translated = re.sub(r"\bBOOLEAN\b", 'INTEGER', translated, flags=re.IGNORECASE)
        translated = translated.replace('SELECT LASTVAL() AS id', 'SELECT last_insert_rowid() AS id')
        translated = re.sub(r"::[A-Za-z_]+", '', translated)
        translated = re.sub(r"RETURNING\s+id", '', translated, flags=re.IGNORECASE)
        return translated

    def execute(self, query, params=None):
        query = self._translate_query(query)
        cur = self.cursor()
        if params is None:
            cur.execute(query)
        else:
            cur.execute(query, params)
        return cur

    def executemany(self, query, params_seq=None):
        query = self._translate_query(query)
        cur = self.cursor()
        if params_seq is None:
            cur.executemany(query)
        else:
            cur.executemany(query, params_seq)
        return cur

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        self.conn.close()


def find_sqlite_db():
    for candidate in SQLITE_DB_CANDIDATES:
        if candidate and os.path.exists(candidate):
            return candidate
    return None


def get_db():
    try:
        return PGConnectionWrapper(DIRECT_URL)
    except Exception as e:
        sqlite_file = find_sqlite_db()
        if sqlite_file:
            print(f"[WARN] PostgreSQL unavailable ({e}), falling back to SQLite database at {sqlite_file}")
            return SQLiteConnectionWrapper(sqlite_file)
        raise
