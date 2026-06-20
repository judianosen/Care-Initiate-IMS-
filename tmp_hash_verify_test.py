import main

h = main.hash_password('AdminPass123!')
print('hash=', h)
print('verify=', main.verify_password(h, 'AdminPass123!'))
