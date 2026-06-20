import os
import re
root = os.path.join(os.getcwd(), 'templates')
pattern = re.compile(r'Staff|staff|Designation|Department')
for dirpath, dirnames, filenames in os.walk(root):
    for f in filenames:
        if f.endswith('.html'):
            path = os.path.join(dirpath, f)
            with open(path, encoding='utf-8', errors='ignore') as fh:
                for i, line in enumerate(fh, 1):
                    if pattern.search(line):
                        print(path, i, line.strip())
