"""Set a partner's coordinates, address, and accepted categories in SQLite.

Usage:
    python scripts/set_partner_location.py <email> <lat> <lng> "<address>" "<categories comma separated>"
"""

import math
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db  # noqa: E402


def _parse_categories(categories_csv: str) -> tuple[list[str] | None, str | None]:
    """Parse and validate comma-separated category names."""
    seen: set[str] = set()
    categories: list[str] = []
    for raw in categories_csv.split(","):
        cleaned = raw.strip().lower()
        if not cleaned:
            continue
        if len(cleaned) > 50:
            return None, "Each category must be at most 50 characters."
        if cleaned not in seen:
            seen.add(cleaned)
            categories.append(cleaned)
    if len(categories) > 20:
        return None, "Cannot specify more than 20 categories."
    return categories, None


def set_partner_location(
    email: str,
    lat: float,
    lng: float,
    address_text: str,
    categories_csv: str,
) -> tuple[bool, str]:
    """Validate inputs and update a partner account's location and accepted categories."""
    cleaned_email = email.strip()
    if not cleaned_email:
        return False, "Email is required."
    if not math.isfinite(lat) or lat < -90.0 or lat > 90.0:
        return False, "lat must be between -90 and 90."
    if not math.isfinite(lng) or lng < -180.0 or lng > 180.0:
        return False, "lng must be between -180 and 180."

    cleaned_address = address_text.strip()
    if len(cleaned_address) > 300:
        return False, "address_text must be at most 300 characters."

    categories, cat_err = _parse_categories(categories_csv)
    if cat_err is not None or categories is None:
        return False, cat_err or "Invalid categories."

    db.init_db()
    user = db.get_user_by_email(cleaned_email)
    if user is None:
        return False, f"No user found with email: {email}"
    if user["role"] != "partner":
        return False, f"User '{user['email']}' has role '{user['role']}', not 'partner'."

    updated = db.update_partner_location(
        email=user["email"],
        lat=lat,
        lng=lng,
        address_text=cleaned_address,
        accepts_categories=categories,
    )
    assert updated is not None
    return (
        True,
        f"Updated location for {updated['email']} "
        f"({updated.get('org_name')}, lat={updated.get('lat')}, lng={updated.get('lng')}, "
        f"categories={categories})",
    )


def main() -> int:
    if len(sys.argv) != 6:
        print(
            'Usage: python scripts/set_partner_location.py <email> <lat> <lng> "<address>" "<categories comma separated>"'
        )
        return 1

    email_arg, lat_arg, lng_arg, address_arg, categories_arg = sys.argv[1:6]
    try:
        lat_val = float(lat_arg)
        lng_val = float(lng_arg)
    except ValueError:
        print("Error: lat and lng must be valid numbers.")
        return 1

    ok, message = set_partner_location(
        email=email_arg,
        lat=lat_val,
        lng=lng_val,
        address_text=address_arg,
        categories_csv=categories_arg,
    )
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
