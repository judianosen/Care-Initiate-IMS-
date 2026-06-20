from starlette.requests import Request
from fastapi.templating import Jinja2Templates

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
class SafeTemplateCache(dict):
    def _normalize_key(self, key):
        try:
            hash(key)
            return key
        except Exception:
            return repr(key)
    def __getitem__(self, key):
        return super().__getitem__(self._normalize_key(key))
    def __setitem__(self, key, value):
        return super().__setitem__(self._normalize_key(key), value)
    def __contains__(self, key):
        return super().__contains__(self._normalize_key(key))
    def get(self, key, default=None):
        return super().get(self._normalize_key(key), default)

templates.env.cache = SafeTemplateCache()
templates.env.cache_size = 0
ctx = {
    'request': req,
    'projects': [],
    'main_accounts': [],
    'subaccounts': [],
    'form_data': {},
    'error': None
}
# Render template directly to avoid TemplateResponse/Starlette binding issues
tmpl = templates.get_template('procurement_request_form.html')
html = tmpl.render(ctx)
print('OK', type(html))
