#!/usr/bin/env python3
"""
Script to convert remaining SQLite syntax to PostgreSQL in main.py
Handles:
- ? parameter placeholders → %s
- datetime('now') → CURRENT_TIMESTAMP
- datetime(column) functions
- INTEGER vs BOOLEAN
"""

import re
import sys

def convert_sqlite_to_postgres(content):
    """Convert SQLite syntax to PostgreSQL"""
    
    # 1. Replace datetime('now') with CURRENT_TIMESTAMP
    content = re.sub(r"datetime\('now'\)", "CURRENT_TIMESTAMP", content)
    
    # 2. Replace strftime with PostgreSQL date format function
    content = re.sub(r"strftime\('([^']+)',\s*'([^']+)'\)", r"TO_CHAR(\2, '\1')", content)
    content = re.sub(r"strftime\('%Y-%m',\s*([^)]+)\)", r"TO_CHAR(\1, 'YYYY-MM')", content)
    
    # 3. Replace parameter placeholders in most cases
    # But be careful with string literals
    lines = content.split('\n')
    for i, line in enumerate(lines):
        # Skip if this line is a comment
        if line.strip().startswith('#'):
            continue
        
        # Handle string-based SQL queries
        in_string = False
        quote_char = None
        result = []
        j = 0
        while j < len(line):
            ch = line[j]
            
            # Track string boundaries
            if ch in ('"', "'") and (j == 0 or line[j-1] != '\\'):
                if not in_string:
                    in_string = True
                    quote_char = ch
                elif ch == quote_char:
                    in_string = False
                    quote_char = None
            
            # Replace ? with %s only inside SQL strings
            if ch == '?' and in_string and quote_char == '"':
                result.append('%s')
            else:
                result.append(ch)
            j += 1
        
        lines[i] = ''.join(result)
    
    content = '\n'.join(lines)
    
    # 4. Replace IS NOT NULL / IS NULL patterns (these are fine as-is in PostgreSQL)
    # No changes needed
    
    # 5. Replace = 0 / = 1 with boolean values for certain columns
    # This is context-specific, so we'll handle it manually in specific places
    
    # 6. Replace .lastrowid with RETURNING id pattern (handled separately)
    content = re.sub(r"cursor\.lastrowid", "cur.fetchone()[0]", content)
    
    return content

if __name__ == "__main__":
    file_path = "main.py"
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    converted = convert_sqlite_to_postgres(content)
    
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(converted)
    
    print(f"✅ Converted {file_path} SQLite syntax to PostgreSQL")
