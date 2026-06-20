import jinja2
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

old = jinja2.environment.Environment._load_template

def new_load_template(self, name, globals=None):
    print('LOAD_TEMPLATE CACHE TYPE:', type(self.cache), repr(self.cache)[:200])
    print('CACHE SIZE:', getattr(self.cache, '__len__', lambda: None)())
    return old(self, name, globals)

jinja2.environment.Environment._load_template = new_load_template

scope = {
    'type': 'http',
    'method': 'GET',
    'path': '/procurement/requests/add',
    'headers': [],
    'client': ('127.0.0.1', 0),
    'server': ('127.0.0.1', 8004),
    'scheme': 'http',
    'query_string': b''
}
req = Request(scope)

templates = Jinja2Templates(directory='templates')
templates.env.cache = {}
templates.env.cache_size = 0
print('SET CACHE TYPE', type(templates.env.cache), templates.env.cache_size)

try:
    resp = templates.TemplateResponse('procurement_request_form.html', {
        'request': req,
        'projects': [],
        'main_accounts': [],
        'subaccounts': [],
        'form_data': {},
        'error': None
    })
    print('OK', type(resp))
except Exception as e:
    import traceback; traceback.print_exc()
