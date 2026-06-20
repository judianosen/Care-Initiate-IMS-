import main

if __name__ == '__main__':
    run_id = 14
    ok = main.create_schedules_and_transactions_for_run(run_id)
    print('create_schedules_and_transactions_for_run returned ->', ok)
