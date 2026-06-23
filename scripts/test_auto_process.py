import importlib, traceback, sys, os, argparse

# Ensure workspace root is on sys.path so `main` can be imported when run from scripts/
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


def parse_ids(arg_ids, pos_ids):
    if arg_ids:
        s = arg_ids
    elif pos_ids:
        s = ' '.join(pos_ids)
    else:
        # sensible defaults taken from recent test runs
        return [12, 15, 14, 13]

    # accept comma or space separated values
    parts = [p for p in (s.replace(',', ' ').split()) if p.strip()]
    ids = []
    for p in parts:
        try:
            ids.append(int(p))
        except ValueError:
            # ignore non-numeric tokens
            pass
    return ids


def main():
    parser = argparse.ArgumentParser(description='Run automated payroll processor for given employee IDs')
    parser.add_argument('--ids', help='Comma or space separated employee DB ids (e.g. "12,15,14")')
    parser.add_argument('pos_ids', nargs='*', help='Positional employee ids (optional)')
    parser.add_argument('--period', default='2026-06', help='Payroll period (YYYY-MM)')
    parser.add_argument('--pay-date', default='2026-06-30', help='Pay date (YYYY-MM-DD)')
    parser.add_argument('--processed-by', default='tester', help='Processed by user identifier')
    args = parser.parse_args()

    ids = parse_ids(args.ids, args.pos_ids)
    if not ids:
        print('No valid employee ids supplied or parsed. Nothing to do.')
        return

    m = importlib.import_module('main')
    try:
        print('Calling process_payroll_run_automated for IDs:', ids)
        r = m.process_payroll_run_automated(args.period, args.pay_date, ids, processed_by=args.processed_by)
        print('RESULT:', r)
    except Exception:
        traceback.print_exc()


if __name__ == '__main__':
    main()
