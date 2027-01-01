"""Operator provisioning CLI (D-015 / O-12).

Operator-only account creation and password reset. There is no HTTP
registration or setup endpoint. Passwords are read only from an interactive
hidden prompt; supplying a password through argv or environment is rejected
before any account operation.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from collections.abc import Callable

from app.core.config import Settings
from app.core.db import build_session_factory
from app.services.auth import create_user_by_operator, reset_password_by_operator

FORBIDDEN_PASSWORD_ENV_VARS = (
    "DWORTH_PASSWORD",
    "DWORTH_NEW_PASSWORD",
    "DWORTH_USER_PASSWORD",
    "PASSWORD",
)


class CliError(Exception):
    pass


def _reject_password_env() -> None:
    present = [name for name in FORBIDDEN_PASSWORD_ENV_VARS if os.environ.get(name)]
    if present:
        raise CliError(
            "Passwords must not be supplied via environment variables "
            f"({', '.join(present)}); use the interactive hidden prompt."
        )


def _prompt_password(prompt: Callable[[str], str], *, confirm: bool) -> str:
    first = prompt("Password: ")
    if not isinstance(first, str) or not first:
        raise CliError("A password is required")
    if confirm:
        second = prompt("Confirm password: ")
        if first != second:
            raise CliError("Passwords do not match")
    return first


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="D-worth operator provisioning commands (no HTTP setup endpoints).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create-user", help="Create a user account (operator only)")
    create.add_argument("--email", required=True, help="User email address")
    create.add_argument(
        "--username",
        default=None,
        help="Optional username (for email-or-username sign-in)",
    )
    create.add_argument(
        "--base-currency", default="INR", help="Reporting currency (default INR)"
    )
    create.add_argument("--timezone", default="Asia/Kolkata", help="Display timezone")

    reset = sub.add_parser(
        "reset-password", help="Reset a user's password (operator only)"
    )
    reset.add_argument("--email", required=True, help="User email address")
    # Password arguments are intentionally not defined; any --password/--new-password
    # flag is rejected by argparse as an unrecognized argument.
    return parser


def main(
    argv: list[str] | None = None,
    *,
    password_prompt: Callable[[str], str] | None = None,
    settings: Settings | None = None,
    session_factory=None,
) -> int:
    raw_argv = list(argv if argv is not None else sys.argv[1:])
    # Reject password flags BEFORE argparse so a supplied secret is never echoed
    # back in usage/error output.
    for arg in raw_argv:
        if (
            arg in ("--password", "--new-password", "-p")
            or arg.startswith("--password=")
            or arg.startswith("--new-password=")
            or arg.startswith("-p=")
        ):
            print(
                "Error: Passwords must not be supplied via command-line arguments",
                file=sys.stderr,
            )
            return 2
    parser = build_parser()
    args = parser.parse_args(raw_argv)
    prompt = password_prompt or getpass.getpass

    try:
        _reject_password_env()

        settings = settings or Settings()
        factory = session_factory or build_session_factory(settings)
        db = factory()
        try:
            if args.command == "create-user":
                password = _prompt_password(prompt, confirm=True)
                user = create_user_by_operator(
                    db,
                    settings,
                    email=args.email,
                    username=args.username,
                    password=password,
                    base_currency=args.base_currency,
                    timezone_name=args.timezone,
                )
                print(f"Created user {user.email} ({user.id})")
            elif args.command == "reset-password":
                password = _prompt_password(prompt, confirm=True)
                user = reset_password_by_operator(
                    db, settings, email=args.email, new_password=password
                )
                print(f"Password reset for {user.email}; existing sessions revoked")
            else:  # pragma: no cover - argparse enforces choices
                raise CliError("Unknown command")
        finally:
            db.close()
    except (CliError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
