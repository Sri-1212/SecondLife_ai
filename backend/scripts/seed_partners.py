"""Seed verified demo partner accounts (NGO, recycler, buyer) into SQLite."""

from pathlib import Path
import secrets
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import auth, db  # noqa: E402

DEMO_PARTNERS = [
    {
        "email": "demo-ngo@secondlife.local",
        "org_name": "GreenHands Demo NGO",
        "org_type": "ngo",
        "city": "Bengaluru",
    },
    {
        "email": "demo-recycler@secondlife.local",
        "org_name": "EcoLoop Demo Recyclers",
        "org_type": "recycler",
        "city": "Bengaluru",
    },
    {
        "email": "demo-buyer@secondlife.local",
        "org_name": "ReCraft Demo Refurbishers",
        "org_type": "buyer",
        "city": "Bengaluru",
    },
]


def seed_demo_partners() -> str:
    """Create or update verified demo partner accounts and return the one-time password."""
    db.init_db()
    demo_password = secrets.token_urlsafe(12)
    password_hash = auth.hash_password(demo_password)

    for partner in DEMO_PARTNERS:
        existing = db.get_user_by_email(partner["email"])
        if existing is None:
            db.create_user(
                email=partner["email"],
                password_hash=password_hash,
                role="partner",
                org_name=partner["org_name"],
                org_type=partner["org_type"],
                city=partner["city"],
                verified=1,
            )
        else:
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
                        existing["id"],
                    ),
                )

    return demo_password


def main() -> int:
    password = seed_demo_partners()
    print("Seeded verified demo partner accounts (for demo use only):")
    for partner in DEMO_PARTNERS:
        print(
            f"  - {partner['email']} | {partner['org_type']} | "
            f"{partner['org_name']} | city={partner['city']}"
        )
    print(f"Demo password (printed once, not saved to any file): {password}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
