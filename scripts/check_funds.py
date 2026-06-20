import sys, json
sys.path.insert(0, r'c:\Users\Administrator\Desktop\ngo_accounting_v7')
import main

def compute_funds():
    with main.get_db() as conn:
        ua_row = conn.execute("SELECT COALESCE(SUM(budget),0) AS ua FROM projects WHERE LOWER(COALESCE(fund_type,'')) = 'unrestricted' AND COALESCE(is_active, true)").fetchone()
        ra_row = conn.execute("SELECT COALESCE(SUM(budget),0) AS ra FROM projects WHERE LOWER(COALESCE(fund_type,'')) = 'restricted' AND COALESCE(is_active, true)").fetchone()
        ea_row = conn.execute("SELECT COALESCE(SUM(budget),0) AS ea FROM projects WHERE LOWER(COALESCE(fund_type,'')) = 'endowment' AND COALESCE(is_active, true)").fetchone()
        if (ea_row is None) or (isinstance(ea_row, tuple) and (ea_row[0] is None)):
            ea_fallback = conn.execute("SELECT COALESCE(SUM(budget),0) AS ea FROM projects WHERE LOWER(project_name) LIKE '%endow%' AND COALESCE(is_active, true)").fetchone()
            ea_row = ea_fallback or ea_row

        def to_float(row, key):
            if row is None:
                return 0.0
            try:
                if isinstance(row, dict):
                    v = row.get(key)
                else:
                    v = row[0]
                return float(v or 0)
            except Exception:
                return 0.0

        unrestricted_amount = to_float(ua_row, 'ua')
        restricted_amount = to_float(ra_row, 'ra')
        endowment_amount = to_float(ea_row, 'ea')

        uutil_row = conn.execute(
            """
            SELECT COALESCE(SUM(t.amount),0) AS uutil
            FROM transactions t
            LEFT JOIN projects p ON t.project = p.project_name
            WHERE t.type = 'Expense' AND (
                t.project IS NULL OR t.project = '' OR LOWER(COALESCE(p.fund_type,'')) = 'unrestricted'
            )
            """
        ).fetchone()

        rutil_row = conn.execute(
            """
            SELECT COALESCE(SUM(t.amount),0) AS rutil
            FROM transactions t
            LEFT JOIN projects p ON t.project = p.project_name
            WHERE t.type = 'Expense' AND LOWER(COALESCE(p.fund_type,'')) = 'restricted'
            """
        ).fetchone()

        endow_util_row = conn.execute(
            """
            SELECT COALESCE(SUM(t.amount),0) AS eutil
            FROM transactions t
            LEFT JOIN projects p ON t.project = p.project_name
            WHERE t.type = 'Expense' AND (
                LOWER(COALESCE(p.fund_type,'')) = 'endowment' OR LOWER(COALESCE(t.description,'')) LIKE '%endow%' OR LOWER(COALESCE(t.main_account,'')) LIKE '%endow%'
            )
            """
        ).fetchone()

        unrestricted_utilized = to_float(uutil_row, 'uutil')
        restricted_utilized = to_float(rutil_row, 'rutil')
        endowment_utilized = to_float(endow_util_row, 'eutil')

        funds = [
            {"type": "Unrestricted", "amount": unrestricted_amount, "utilized": unrestricted_utilized, "balance": unrestricted_amount - unrestricted_utilized},
            {"type": "Restricted", "amount": restricted_amount, "utilized": restricted_utilized, "balance": restricted_amount - restricted_utilized},
            {"type": "Endowment", "amount": endowment_amount, "utilized": endowment_utilized, "balance": endowment_amount - endowment_utilized},
        ]
        return funds

if __name__ == '__main__':
    try:
        funds = compute_funds()
        print(json.dumps(funds, indent=2))
    except Exception as e:
        import traceback
        traceback.print_exc()
        print('ERROR', e)
