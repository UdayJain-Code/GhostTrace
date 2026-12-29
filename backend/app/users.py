"""Creates a real account.

    python -m app.users --email asha@company.example --name "Asha Nair" --role OWNER
"""
import argparse
import getpass
import sys

from sqlalchemy import select

from .db import SessionLocal
from .models import User
from .security import hash_password

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create a GhostTrace account.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--role", required=True, choices=["OWNER", "ANALYST"])
    args = parser.parse_args()
    password = getpass.getpass("Password (at least 10 characters): ")
    if len(password) < 10:
        sys.exit("That password is too short.")
    email = args.email.strip().lower()
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == email)):
            sys.exit("That email already has an account.")
        db.add(User(email=email, name=args.name.strip(), role=args.role, password_hash=hash_password(password)))
        db.commit()
    print(f"Created {email}.")
