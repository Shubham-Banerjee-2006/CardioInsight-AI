"""Command-line helpers:  python -m app.cli create-admin --email you@example.com  (password via prompt or ADMIN_PASSWORD)"""
import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.core.security import hash_password, password_problems, utcnow
from app.db import SessionLocal
from app.models import Role, User


def ensure_admin(email: str, password: str, name: str = "Administrator") -> str:
    problems = password_problems(password, email)
    if problems:
        raise SystemExit("Admin password needs: " + ", ".join(problems))
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user:
            return "exists"
        db.add(User(email=email.lower(), full_name=name, password_hash=hash_password(password), role=Role.ADMIN,
                    email_verified=True, terms_accepted_at=utcnow()))
        db.commit()
        return "created"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-admin")
    c.add_argument("--email", required=True)
    c.add_argument("--name", default="Administrator")
    a = ap.parse_args(argv)
    if a.cmd == "create-admin":
        pw = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
        print(f"admin {ensure_admin(a.email, pw, a.name)}")


if __name__ == "__main__":
    sys.exit(main())
