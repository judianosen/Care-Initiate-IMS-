import main
routes = [r.path for r in main.app.routes if '/login' in r.path or '/logout' in r.path or '/admin' in r.path or '/users' in r.path]
print(routes)
