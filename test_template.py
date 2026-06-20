#!/usr/bin/env python
import sys
sys.path.insert(0, r'c:\Users\Administrator\Desktop\ngo_accounting_v7')

from jinja2 import Template

try:
    with open(r'c:\Users\Administrator\Desktop\ngo_accounting_v7\templates\procurement_competitive_bid_analysis.html', 'r', encoding='utf-8') as f:
        content = f.read()
    
    template = Template(content)
    print('Template syntax is valid')
    
    # Try to render with the same context as the route
    context = {
        "request": None,  # Mock request
        "vendor_names": ["Vendor A", "Vendor B", "Vendor C"],
        "vendor_names_json": '["Vendor A", "Vendor B", "Vendor C"]',
        "items": [],
        "submitted": False,
        "submission": None,
    }
    
    result = template.render(**context)
    print('Template rendered successfully')
    print('First 500 chars:', result[:500])
    
except Exception as e:
    print(f'ERROR: {e}')
    import traceback
    traceback.print_exc()