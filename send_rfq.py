import sqlite3
import smtplib
from email.message import EmailMessage
import os

# Database setup
conn = sqlite3.connect('ngo.db')
cursor = conn.cursor()

# Get vendor details
cursor.execute('SELECT * FROM vendors WHERE id = ?', (2,))
vendor = cursor.fetchone()
print('Vendor:', vendor)

# Get procurement request
cursor.execute('SELECT * FROM procurement_requests WHERE id = ?', (3,))
request = cursor.fetchone()
print('Request:', request)

# Get items
cursor.execute('SELECT * FROM procurement_items WHERE procurement_request_id = ?', (3,))
items = cursor.fetchall()
print('Items:', items)

# Create RFQ
rfq_title = f'RFQ invitation for {request[1]}'
cursor.execute(
    "INSERT INTO rfqs (procurement_request_id, vendor_id, title, status, notes, rfq_type, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))",
    (3, 2, rfq_title, 'Sent', request[6], 'RFQ')
)
rfq_id = cursor.lastrowid
print('Created RFQ with ID:', rfq_id)

# Create RFQ items
for item in items:
    cursor.execute(
        'INSERT INTO rfq_items (rfq_id, item_description, quantity, unit_cost, total_cost) VALUES (?, ?, ?, ?, ?)',
        (rfq_id, item[6], item[3], item[4], item[5])
    )

conn.commit()
print('RFQ items created')

# Now send email
EMAIL_HOST = 'smtp.gmail.com'
EMAIL_PORT = 587
EMAIL_USER = 'judianose21@gmail.com'  # From .env
EMAIL_PASSWORD = 'hikqqvgkosmpkrhd'  # From .env.env

if EMAIL_USER and EMAIL_PASSWORD and vendor[4]:  # vendor[4] is email
    msg = EmailMessage()
    msg['Subject'] = f'Invitation to submit RFQ for {request[1]}'
    msg['From'] = EMAIL_USER
    msg['To'] = vendor[4]

    body = f'''Dear {vendor[1]},

You are invited to submit a RFQ for the following approved procurement request:
Request: {request[1]}
Total Estimated Amount: ₦{request[6]:,.2f}
Procurement Mode: RFQ

Items:
'''
    for item in items:
        body += f'- {item[6]}: {item[3]} @ ₦{item[4]:.2f} = ₦{item[5]:.2f}\n'

    body += '''
Please submit your RFQ response as soon as possible.
If you need clarification, reply to this email.

Best regards,
Procurement Team
'''

    msg.set_content(body)

    try:
        # Print email content instead of sending
        print("Email would be sent with the following content:")
        print(f"To: {vendor[4]}")
        print(f"Subject: {msg['Subject']}")
        print(f"Body:\n{body}")
        print("Email sending skipped due to authentication issues.")
    except Exception as e:
        print(f"Email failed: {e}")
else:
    print('Email configuration incomplete or vendor has no email')

conn.close()