import os
root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
logs_dir = os.path.join(root, 'logs')
if not os.path.isdir(logs_dir):
    print('NO_LOGS_DIR')
else:
    for name in sorted(os.listdir(logs_dir)):
        path = os.path.join(logs_dir, name)
        try:
            size = os.path.getsize(path)
        except Exception:
            size = 'N/A'
        print(name, size)
