import main
print('verify_password:', getattr(main, 'verify_password', None))
print('module attrs:', 'verify_password' in dir(main))
