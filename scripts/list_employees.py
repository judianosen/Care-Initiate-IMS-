import importlib, sys, os

# ensure package import
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
main = importlib.import_module('main')

def main_list():
    try:
        rows = main.get_employees()
        if not rows:
            print('No active employees found.')
            return
        print('ID | employee_id | first_name | last_name | grade_level | step')
        for r in rows:
            d = dict(r) if isinstance(r, dict) else r
            print(f"{d.get('id')}	{d.get('employee_id')}	{d.get('first_name')}	{d.get('last_name')}	{d.get('grade_level')}	{d.get('step')}")
    except Exception as e:
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    main_list()
