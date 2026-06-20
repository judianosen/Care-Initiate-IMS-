from main import admin_create_sample_payroll_get

# Call the admin GET helper directly, passing None for request and the test token.
resp = admin_create_sample_payroll_get(None, token='dev-sample-token')
print('Resp type:', type(resp))
# Try to print redirect target or JSON
if hasattr(resp, 'status_code'):
    print('status_code:', resp.status_code)
if hasattr(resp, 'body'):
    try:
        print('body:', resp.body)
    except Exception:
        pass
if hasattr(resp, 'url'):
    print('url:', resp.url)
if hasattr(resp, 'headers'):
    print('headers:', resp.headers)
