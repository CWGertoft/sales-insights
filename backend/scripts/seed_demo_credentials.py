"""Provision five fixed, clearly demo-only passwords after the CSV import."""

import argparse

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.security import password_hasher
from app.db.database import database_url
from app.db.models import User, UserCredential

# These are public case credentials, not real customer passwords or API secrets.
DEMO_PASSWORDS = {
    "U01": "Demo-U01-Fjall!2026",
    "U02": "Demo-U02-Polarglans!2026",
    "U03": "Demo-U03-Lumo!2026",
    "U04": "Demo-U04-Kastanj!2026",
    "U05": "Demo-U05-Averma!2026",
}


def seed_demo_credentials(db: Session) -> None:
    with db.begin():
        for user_id, password in DEMO_PASSWORDS.items():
            user = db.get(User, user_id)
            if user is None:
                raise ValueError(
                    f"Missing user {user_id}; import the CSV dataset before seeding"
                )
            if db.get(UserCredential, user_id) is None:
                db.add(
                    UserCredential(
                        user_id=user_id,
                        password_hash=password_hasher.hash(password),
                    )
                )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed demo-only login credentials")
    engine = create_engine(database_url())
    try:
        with Session(engine) as db:
            seed_demo_credentials(db)
    except ValueError as error:
        parser.exit(1, f"Credential seed failed: {error}\n")
    finally:
        engine.dispose()
    print("Five demo user credentials are ready; see README.md for login details")


if __name__ == "__main__":
    main()
