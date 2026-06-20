#!/usr/bin/env python3
"""Test script to verify procurement item creation works."""
import requests
import sys

def test_add_procurement_request():
    url = 'http://127.0.0.1:8000/procurement/requests/add'
    
    # Simulate form data with multiple items
    data = {
        'title': 'Test Procurement - Laptop & Accessories',
        'department': 'IT Department',
        'project': '',
        'requested_by': 'Test User',
        'procurement_method': 'RFQ',
        'notes': 'Testing Add Item functionality for procurement',
        'main_account_code': '',
        'sub_account_code': '',
        'item_description': ['Laptop Dell XPS', 'Wireless Mouse', 'USB-C Cable'],
        'item_quantity': ['5', '10', '20'],
        'item_unit_cost': ['1000.00', '50.00', '15.00']
    }
    
    try:
        session = requests.Session()
        response = session.post(url, data=data, allow_redirects=False)
        
        print(f'Response Status: {response.status_code}')
        
        if response.status_code == 303:
            print('✓ SUCCESS: Request created and redirected')
            print(f'  Location: {response.headers.get("Location", "N/A")}')
            return True
        else:
            print(f'✗ FAILED: Unexpected status code')
            print(f'  Response: {response.text[:500]}')
            return False
    except Exception as e:
        print(f'✗ ERROR: {str(e)}', file=sys.stderr)
        return False

if __name__ == '__main__':
    success = test_add_procurement_request()
    sys.exit(0 if success else 1)
