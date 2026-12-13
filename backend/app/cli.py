import argparse
import getpass
import os
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from email_validator import validate_email
from sqlalchemy import delete, select

from app.core.config import BACKEND_ROOT, Settings
from app.core.database import make_engine, make_sessions
from app.core.security import hasher
from app.models import Product, SessionToken, User
from app.services.audit import audit


def migrate(engine):
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Granite local administration")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Apply database migrations")
    admin = commands.add_parser("create-user", help="Create a user using an interactive password prompt")
    admin.add_argument("--email", required=True)
    admin.add_argument("--role", choices=["admin", "analyst", "sales", "viewer"], default="admin")
    disable = commands.add_parser("disable-user", help="Disable a compromised account and revoke its sessions")
    disable.add_argument("--email", required=True)
    commands.add_parser("seed-products", help="Add requirement-sourced DRAFT product categories (no verified brochure claims)")
    backup = commands.add_parser("backup", help="Create a consistent SQLite backup; never overwrites a file")
    backup.add_argument("destination", type=Path)
    args = parser.parse_args()
    settings = Settings()
    engine = make_engine(settings)
    try:
        if args.command == "init":
            migrate(engine)
            print("Database migrations applied. No default account was created.")
        elif args.command == "create-user":
            email = validate_email(args.email, check_deliverability=False).normalized.lower()
            password = getpass.getpass("Password (at least 12 characters): ")
            if len(password) < 12 or len(password) > 256:
                parser.error("Password must be between 12 and 256 characters.")
            if password != getpass.getpass("Confirm password: "):
                parser.error("Passwords do not match.")
            with make_sessions(engine)() as db:
                if db.scalar(select(User).where(User.email == email)):
                    parser.error("That account already exists.")
                user = User(email=email, password_hash=hasher.hash(password), role=args.role)
                db.add(user)
                db.flush()
                audit(db, user.id, "user.created_locally", "user", user.id)
                db.commit()
            print("User created. No credentials have been printed or saved in source files.")
        elif args.command == "disable-user":
            with make_sessions(engine)() as db:
                user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
                if not user:
                    parser.error("Account not found.")
                user.active = False
                db.execute(delete(SessionToken).where(SessionToken.user_id == user.id))
                audit(db, None, "user.disabled_locally", "user", user.id)
                db.commit()
            print("Account disabled and all its sessions revoked.")
        elif args.command == "seed-products":
            categories = [
                "Rough Granite Blocks", "Granite Slabs", "Countertops", "Granite Tiles", "Ready-to-install Products",
                "Black Galaxy Granite", "Tan Brown Granite", "Absolute Black Granite", "Kashmir White Granite",
                "Steel Grey Granite", "Flamed Granite Pavers & Kerbs", "Viscount White Granite", "Colonial White Granite",
            ]
            from app.core.countries import TOP_GRANITE_MARKETS

            with make_sessions(engine)() as db:
                for category in categories:
                    if not db.scalar(select(Product).where(Product.name == category)):
                        db.add(Product(name=category, category=category, target_countries=list(TOP_GRANITE_MARKETS.keys()),
                            description="Requirement-sourced draft category. Original brochure not supplied; review before activation."))
                audit(db, None, "products.seeded_as_drafts", "product", "requirement-categories")
                db.commit()
            print("Draft categories added. No specifications, certifications, capacity or availability invented.")
        elif args.command == "backup":
            if not settings.db_path.exists():
                parser.error("Initialize the database first.")
            args.destination.parent.mkdir(parents=True, exist_ok=True)
            # Exclusive creation prevents accidentally destroying a previous backup.
            fd = os.open(args.destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
            with sqlite3.connect(f"file:{settings.db_path}?mode=ro", uri=True) as source:
                with sqlite3.connect(args.destination) as target:
                    source.backup(target)
                    if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise RuntimeError("Backup integrity check failed.")
            print("Consistent backup created. Store it on encrypted media and test restoration.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()