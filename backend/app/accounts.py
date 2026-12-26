"""Manage who can sign in. Run from backend/:

    python -m app.accounts add you@example.com
    python -m app.accounts password you@example.com
    python -m app.accounts remove you@example.com
    python -m app.accounts list
"""

import argparse
import getpass
import sys

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.account import Account
from app.services.auth import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    hash_password,
    normalize_email,
    set_password,
)


def ask_password() -> str:
    print(f"Choose a password of at least {MIN_PASSWORD_LENGTH} characters. It stays hidden as you type.")
    password = getpass.getpass("Password: ")
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        sys.exit(f"Use {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters. Nothing was changed.")
    if getpass.getpass("Same password again: ") != password:
        sys.exit("The passwords don't match. Nothing was changed.")
    return password


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage who can sign in.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("add", "create an account"),
        ("password", "change a password and sign the account out everywhere"),
        ("remove", "delete an account"),
    ):
        commands.add_parser(name, help=help_text).add_argument("email")
    commands.add_parser("list", help="show all accounts")
    args = parser.parse_args()

    with SessionLocal() as db:
        if args.command == "list":
            for email in db.scalars(select(Account.email).order_by(Account.email)):
                print(email)
            return

        email = normalize_email(args.email)
        account = db.scalar(select(Account).where(Account.email == email))
        if args.command == "add":
            if "@" not in email or len(email) > 255:
                sys.exit("That isn't an email address.")
            if account:
                sys.exit(f"{email} already has an account.")
            db.add(Account(email=email, password_hash=hash_password(ask_password())))
            db.commit()
            print(f"Created an account for {email}.")
        elif account is None:
            sys.exit(f"{email} has no account.")
        elif args.command == "password":
            set_password(account, ask_password(), db)
            print(f"Changed the password for {email}.")
        else:
            db.delete(account)
            db.commit()
            print(f"Removed {email}.")


if __name__ == "__main__":
    main()
