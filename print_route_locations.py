import main
for route in main.app.routes:
    if route.path == '/login':
        print('path:', route.path)
        print('methods:', route.methods)
        print('name:', route.name)
        endpoint = route.endpoint
        print('endpoint:', endpoint)
        print('module:', endpoint.__module__)
        print('filename:', endpoint.__code__.co_filename)
        print('lineno:', endpoint.__code__.co_firstlineno)
        print('---')
