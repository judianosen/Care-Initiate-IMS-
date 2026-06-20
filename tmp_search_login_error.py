text = open('tmp_admin_create_debug_out.txt', 'r', encoding='utf-8', errors='replace').read()
for phrase in ['Invalid username or password', 'Invalid role selected for this user', 'User account is inactive']:
    print(phrase, phrase in text)
print('---')
print(text[:1000])
