from main import get_db, generate_qr_token


def main():
    try:
        with get_db() as conn:
            print('DB connection OK')
        token = generate_qr_token('TEST_EMP')
        print('Generated token:', token)
    except Exception:
        import traceback
        traceback.print_exc()
        raise


if __name__ == '__main__':
    main()
