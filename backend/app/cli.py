"""Operator commands run inside the backend container."""

from __future__ import annotations

import argparse
import secrets
import sys

from app.db import SessionLocal
from app.models import RecoveryCode, User
from app.security import CLEARED_MFA_SECRET, hash_password


def reset_admin(email: str | None) -> int:
    db = SessionLocal()
    try:
        query = db.query(User)
        if email:
            user = query.filter(User.email == email.lower()).one_or_none()
        else:
            user = query.filter(User.role == "admin").order_by(User.created_at.asc()).first()
        if not user:
            print("No matching admin user.", file=sys.stderr)
            return 1
        temp = secrets.token_urlsafe(18)
        user.password_hash = hash_password(temp)
        user.must_change_password = True
        user.mfa_enabled = False
        user.mfa_secret_encrypted = CLEARED_MFA_SECRET
        user.failed_logins = 0
        user.locked_until = None
        db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).delete()
        db.commit()
        print(f"Admin: {user.email}")
        print(f"Temporary password: {temp}")
        print("This password is shown once. The next login must set a new password and MFA.")
        return 0
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="raptorscout")
    sub = parser.add_subparsers(dest="command", required=True)
    reset = sub.add_parser("reset-admin")
    reset.add_argument("--email", default="")
    args = parser.parse_args(argv)
    if args.command == "reset-admin":
        return reset_admin(args.email or None)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
