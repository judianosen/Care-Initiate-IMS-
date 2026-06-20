from database import SessionLocal
import models

def test_models():
    db = SessionLocal()

    try:
        # simple sanity checks
        donors = db.query(models.Donor).limit(1).all()
        accounts = db.query(models.Account).limit(1).all()

        print("✅ Models working")
        print("Donors sample:", donors)
        print("Accounts sample:", accounts)

    except Exception as e:
        print("❌ Model test failed:", e)

    finally:
        db.close()

if __name__ == "__main__":
    test_models()
