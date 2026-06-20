"""Run the competitive bid analyses list query to reproduce DB errors."""
import traceback
from db_postgres import get_db


def main():
    try:
        with get_db() as conn:
            rows = conn.execute("SELECT * FROM competitive_bid_analyses ORDER BY created_at DESC").fetchall()
            cbas = []
            for row in rows:
                r = dict(row)
                winner_name = r.get('winner_vendor_name')
                wid = r.get('winner_vendor_id')
                if not winner_name and wid:
                    try:
                        v = conn.execute("SELECT name FROM vendors WHERE id = %s", (wid,)).fetchone()
                        if v:
                            winner_name = v['name'] if isinstance(v, dict) else v[0]
                    except Exception:
                        winner_name = None
                r['winner_vendor_name'] = winner_name
                cbas.append(r)
            print('ROWS:', len(cbas))
    except Exception:
        traceback.print_exc()


if __name__ == '__main__':
    main()
