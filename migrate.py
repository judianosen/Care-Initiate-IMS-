import sqlite3
from database import SessionLocal
import models

SQLITE_DB = "ngo.db"

def migrate():
    sqlite_conn = sqlite3.connect(SQLITE_DB)
    sqlite_conn.row_factory = sqlite3.Row
    cur = sqlite_conn.cursor()

    db = SessionLocal()

    try:
        # donors
        for row in cur.execute("SELECT * FROM donors"):
            db.add(models.Donor(
                name=row["name"],
                email=row["email"],
                phone=row["phone"]
            ))

        # accounts
        for row in cur.execute("SELECT * FROM accounts"):
            db.add(models.Account(
                account_name=row["account_name"],
                balance=row["balance"]
            ))

        # transactions
        for row in cur.execute("SELECT * FROM transactions"):
            db.add(models.Transaction(
                date=row["date"],
                account_name=row["account_name"],
                type=row["type"],
                amount=row["amount"],
                description=row["description"]
            ))

        # projects
        for row in cur.execute("SELECT * FROM projects"):
            db.add(models.Project(
                name=row["name"],
                sector=row["sector"],
                budget=row["budget"]
            ))

        db.commit()
        print("✅ Migration completed")

    except Exception as e:
        db.rollback()
        print("❌ Migration failed:", e)

    finally:
        db.close()
        sqlite_conn.close()


if __name__ == "__main__":
    migrate()
