import sqlite3

conn = sqlite3.connect('ngo.db')
conn.row_factory = sqlite3.Row

for tbl in ['email_logs', 'email_queue']:
    try:
        rows = conn.execute(f'SELECT COUNT(*) AS cnt FROM {tbl}').fetchone()
        print(f'{tbl}:', rows['cnt'])
    except Exception as e:
        print(f'{tbl} error:', e)

print('--- email_logs ---')
for row in conn.execute('SELECT recipient_email, status, error_message, sent_at FROM email_logs ORDER BY id DESC LIMIT 10'):
    print(dict(row))

print('--- email_queue ---')
for row in conn.execute('SELECT id, recipient_email, status, retries, error_message FROM email_queue ORDER BY id DESC LIMIT 10'):
    print(dict(row))

conn.close()
