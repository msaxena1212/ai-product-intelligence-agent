"""Create this project's own MariaDB database, user, tables and demo data.

Asks for the MariaDB root password, uses it once and never stores it. The app
user gets a random password, which is written only to backend/.env.

Run from the project root:
    backend\\.venv\\Scripts\\python.exe scripts\\setup_local_db.py
"""

import argparse
import asyncio
import getpass
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

import pymysql

BACKEND = Path(__file__).resolve().parent.parent / "backend"
HOST = "127.0.0.1"
DATABASE = "product_intelligence"
USER = "product_app"
DEMO_SLUG = "product-intelligence-demo"


def create_database(root, reset_password: bool) -> str:
    """Create the database and user. Returns the user's new password."""
    password = secrets.token_hex(24)

    with root.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = %s",
            (DATABASE,),
        )
        tables = {row[0] for row in cur.fetchall()}
        if tables and "alembic_version" not in tables:
            sys.exit(
                f"Stopped: database '{DATABASE}' already has tables that this "
                "project did not create. Nothing was changed."
            )

        cur.execute(
            "SELECT COUNT(*) FROM mysql.user WHERE User = %s AND Host = 'localhost'",
            (USER,),
        )
        user_exists = cur.fetchone()[0] > 0
        if user_exists and not reset_password:
            sys.exit(
                f"Stopped: user '{USER}' already exists. Nothing was changed.\n"
                "If it belongs to this project, run again with --reset-password."
            )

        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DATABASE}`")
        action = "ALTER" if user_exists else "CREATE"
        cur.execute(f"{action} USER '{USER}'@'localhost' IDENTIFIED BY %s", (password,))
        # "_" is a wildcard in GRANT, so escape it to match this database only.
        pattern = DATABASE.replace("_", r"\_")
        cur.execute(f"GRANT ALL PRIVILEGES ON `{pattern}`.* TO '{USER}'@'localhost'")

    return password


def update_env(env_file: Path, url: str) -> None:
    """Point .env at the new database, keeping a one-time backup of the old file."""
    backup = env_file.with_name(".env.before-mariadb")  # ignored by git
    if not backup.exists():
        shutil.copy2(env_file, backup)

    text = env_file.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    for name in ("DATABASE_URL", "DATABASE_URL_POOLED"):
        line = f'{name}="{url}"'
        text, count = re.subn(
            rf"^{name}[ \t]*=[^\r\n]*", lambda _: line, text, flags=re.MULTILINE
        )
        if count == 0:
            text = text.rstrip("\r\n") + newline + line + newline
    env_file.write_bytes(text.encode("utf-8"))


def load_demo_data() -> None:
    from fastapi import UploadFile
    from sqlalchemy import select

    from app.api.ingestion import upload_product_events
    from app.api.products import create_product
    from app.database.session import SessionLocal
    from app.models import Product
    from app.schemas.product import ProductCreate

    with SessionLocal() as db:
        if db.scalar(select(Product).where(Product.slug == DEMO_SLUG)):
            print("Demo data already present.")
            return
        product = create_product(
            ProductCreate(name="Product Intelligence Demo", slug=DEMO_SLUG), db
        )
        with open(BACKEND / "sample_product_events.csv", "rb") as sample:
            upload = UploadFile(sample, filename="sample_product_events.csv")
            job = asyncio.run(upload_product_events(product.id, upload, db))
        print(f"Loaded demo product with {job.accepted_rows} events.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Set up the local MariaDB database.")
    parser.add_argument("--port", type=int, default=3306)
    parser.add_argument("--env-file", type=Path, default=BACKEND / ".env")
    parser.add_argument("--reset-password", action="store_true")
    args = parser.parse_args(argv)

    if not args.env_file.exists():
        sys.exit(f"Stopped: {args.env_file} not found. Copy backend/.env.example first.")

    root_password = getpass.getpass("MariaDB root password (hidden as you type): ")
    try:
        root = pymysql.connect(
            host=HOST, port=args.port, user="root", password=root_password
        )
    except pymysql.err.OperationalError as exc:
        sys.exit(
            "Could not log in as root. Check the password and that MariaDB is "
            f"running. Nothing was changed.\nDetails: {exc.args[-1]}"
        )

    with root:
        password = create_database(root, args.reset_password)
    url = f"mysql+pymysql://{USER}:{password}@{HOST}:{args.port}/{DATABASE}"
    update_env(args.env_file, url)
    print(f"Created database '{DATABASE}' and user '{USER}', and updated .env.")

    os.environ["DATABASE_URL"] = os.environ["DATABASE_URL_POOLED"] = url
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    load_demo_data()
    print("Done. The database is ready.")


if __name__ == "__main__":
    main()
