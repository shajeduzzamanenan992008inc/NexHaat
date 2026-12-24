#!/usr/bin/env python3
"""Trusted server-side utility to assign or revoke the Firebase `admin` custom claim.

Security invariants:
- Reads `ADMIN_EMAIL` strictly from environment configuration (never hardcoded).
- Fails closed when `ADMIN_EMAIL` is missing/invalid or credentials are absent.
- Defaults to dry-run mode; mutates claims only when `--confirm` is explicitly supplied.
- Never prints private keys, service-account JSON contents, or tokens.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def resolve_admin_email(env: dict[str, str] | None = None) -> str:
    """Resolve and validate canonical ADMIN_EMAIL from environment mapping."""
    source = os.environ if env is None else env
    email = (source.get("ADMIN_EMAIL") or "").strip().lower()
    if not email:
        raise ValueError("ADMIN_EMAIL is not set in the environment.")
    if not EMAIL_PATTERN.fullmatch(email):
        raise ValueError("ADMIN_EMAIL is not a valid email address.")
    return email


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Assign or revoke Firebase Auth custom claim `{admin: true}` for ADMIN_EMAIL."
    )
    parser.add_argument(
        "--revoke",
        action="store_true",
        help="Remove the `admin` custom claim instead of granting it.",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Apply the change via Firebase Admin SDK (omitting performs a dry-run).",
    )
    args = parser.parse_args(argv)

    try:
        admin_email = resolve_admin_email()
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    target_value = not args.revoke
    if not args.confirm:
        print(
            f"DRY-RUN: would set custom claim admin={target_value} "
            f"for ADMIN_EMAIL (env-sourced, length={len(admin_email)}). "
            "Pass --confirm after owner approval to apply."
        )
        return 0

    try:
        import firebase_admin
        from firebase_admin import auth, credentials
    except ImportError:
        print(
            "ERROR: firebase-admin SDK is not installed in this environment.",
            file=sys.stderr,
        )
        return 1

    sa_path = (os.environ.get("FIREBASE_SERVICE_ACCOUNT_PATH") or "").strip()
    if not firebase_admin._apps:
        if sa_path:
            firebase_admin.initialize_app(credentials.Certificate(sa_path))
        else:
            firebase_admin.initialize_app()

    user = auth.get_user_by_email(admin_email)
    if not user.email_verified:
        print(
            "ERROR: target account email is not verified; refusing to grant admin claim.",
            file=sys.stderr,
        )
        return 1

    existing_claims = dict(user.custom_claims or {})
    existing_claims["admin"] = target_value
    auth.set_custom_user_claims(user.uid, existing_claims)
    print(f"OK: updated custom claim admin={target_value} for verified UID {user.uid}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
