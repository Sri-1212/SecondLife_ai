"""Ensure demo citizen & partner accounts exist with a chosen password and verify logins."""

import argparse
import getpass
from pathlib import Path
import sys

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import auth, db, main as app_main  # noqa: E402
from scripts.seed_market import DEMO_CITIZENS  # noqa: E402
from scripts.seed_partners import DEMO_PARTNERS  # noqa: E402

MIN_PASSWORD_LENGTH = 8


def _set_citizen_password(user_id: str, password_hash: str) -> None:
    """Update only password_hash for an existing demo citizen account."""
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ? AND role = 'citizen'",
            (password_hash, user_id),
        )


def _set_partner_verified_password(user_id: str, partner: dict, password_hash: str) -> None:
    """Update an existing demo partner account to verified with the new password."""
    with db.get_connection() as conn:
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, role = 'partner', org_name = ?,
                org_type = ?, city = ?, verified = 1
            WHERE id = ?
            """,
            (
                password_hash,
                partner["org_name"],
                partner["org_type"],
                partner["city"],
                user_id,
            ),
        )


def _count_open_sell_listings(user_id: str) -> int:
    """Count open, visible sell listings owned by a user."""
    with db.get_connection() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM listings
            WHERE user_id = ?
              AND path = 'sell'
              AND status = 'open'
              AND COALESCE(hidden, 0) = 0
            """,
            (user_id,),
        ).fetchone()
    return int(row["cnt"] or 0) if row else 0


def ensure_demo_accounts(password: str) -> list[dict]:
    """Ensure all 6 demo citizens and 3 demo partners exist with the chosen password."""
    if len(password) < MIN_PASSWORD_LENGTH or not password.strip():
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")

    db.init_db()
    accounts: list[dict] = []

    for citizen in DEMO_CITIZENS:
        existing = db.get_user_by_email(citizen["email"])
        pw_hash = auth.hash_password(password)
        if existing is None:
            user = db.create_user(
                email=citizen["email"],
                password_hash=pw_hash,
                role="citizen",
                city=citizen["city"],
                verified=1,
            )
        else:
            _set_citizen_password(existing["id"], pw_hash)
            user = db.get_user(existing["id"])
            assert user is not None
        accounts.append(user)

    for partner in DEMO_PARTNERS:
        existing = db.get_user_by_email(partner["email"])
        pw_hash = auth.hash_password(password)
        if existing is None:
            user = db.create_user(
                email=partner["email"],
                password_hash=pw_hash,
                role="partner",
                org_name=partner["org_name"],
                org_type=partner["org_type"],
                city=partner["city"],
                verified=1,
            )
        else:
            _set_partner_verified_password(existing["id"], partner, pw_hash)
            user = db.get_user(existing["id"])
            assert user is not None
        accounts.append(user)

    return accounts


def verify_logins(accounts: list[dict], password: str) -> list[tuple[str, bool, int]]:
    """Verify POST /api/auth/login through FastAPI TestClient for every demo account."""
    results: list[tuple[str, bool, int]] = []
    app_main.reset_rate_limiter()
    with TestClient(app_main.app) as client:
        for account in accounts:
            email = account["email"]
            res = client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
            )
            ok = res.status_code == 200 and bool(res.json().get("access_token"))
            results.append((email, ok, res.status_code))
    return results


def _print_summary_table(accounts: list[dict]) -> None:
    """Print summary table of demo accounts and open sell listing counts."""
    rows = []
    for acct in accounts:
        open_sell = _count_open_sell_listings(acct["id"]) if acct["role"] == "citizen" else 0
        rows.append(
            (
                acct["email"],
                acct["role"],
                acct.get("city") or "-",
                acct.get("org_type") or "-",
                "yes" if acct.get("verified") else "no",
                str(open_sell),
            )
        )

    headers = ("email", "role", "city", "org_type", "verified", "open_sell_listings")
    widths = [
        max(len(headers[i]), *(len(r[i]) for r in rows))
        for i in range(len(headers))
    ]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print("\nDemo accounts summary:")
    print(fmt.format(*headers))
    print(fmt.format(*("-" * w for w in widths)))
    for row in rows:
        print(fmt.format(*row))


def _build_arg_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for demo_setup.py."""
    parser = argparse.ArgumentParser(
        description="Set up demo citizen & partner accounts and verify FastAPI login."
    )
    parser.add_argument(
        "--password",
        default=None,
        help="Password to set for all demo accounts (min 8 chars). Prompts via getpass if omitted.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    password = args.password
    if password is None:
        password = getpass.getpass("Enter demo account password (min 8 chars): ")

    if len(password) < MIN_PASSWORD_LENGTH or not password.strip():
        parser.error(f"--password must be at least {MIN_PASSWORD_LENGTH} characters long.")

    db_path = Path(db.DB_PATH).resolve()
    print(f"SQLite database: {db_path}")

    accounts = ensure_demo_accounts(password)
    login_results = verify_logins(accounts, password)

    print("\nLogin verification:")
    all_ok = True
    for email, ok, status_code in login_results:
        if ok:
            print(f"OK {email}")
        else:
            print(f"FAIL {email} {status_code}")
            all_ok = False

    _print_summary_table(accounts)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
