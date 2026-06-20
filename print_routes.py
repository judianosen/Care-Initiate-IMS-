import main
for route in main.app.routes:
    if route.path == '/login':
        print(route.path, route.methods, route.name, route.endpoint)
    else:
        pass
print('total login routes:', sum(1 for route in main.app.routes if route.path == '/login'))
