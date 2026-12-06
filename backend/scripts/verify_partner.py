"""Verify a registered partner account by email: python scripts/verify_partner.py <email>."""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db  # noqa: E402


def verify_partner_email(email: str) -> tuple[bool, str]:
    """Mark a registered partner account as verified in SQLite."""
    db.init_db()
    user = db.get_user_by_email(email)
    if user is None:
        return False, f"No user found with email: {email}"
    if user["role"] != "partner":
        return False, f"User '{user['email']}' has role '{user['role']}', not 'partner'."

    updated = db.set_user_verified(user["email"], True)
    assert updated is not None
    return (
        True,
        f"Verified partner: {updated['email']} "
        f"({updated.get('org_name')}, {updated.get('org_type')}, {updated.get('city')})",
    )


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        print("Usage: python scripts/verify_partner.py <email>")
        return 1

    ok, message = verify_partner_email(sys.argv[1].strip())
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
