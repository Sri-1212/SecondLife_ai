"""Restore a hidden listing's visibility: python scripts/unhide_listing.py <listing_id>."""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db  # noqa: E402


def restore_listing(listing_id: str) -> tuple[bool, str]:
    """Set hidden = 0 on a listing by ID in SQLite."""
    db.init_db()
    listing = db.get_listing(listing_id)
    if listing is None:
        return False, f"No listing found with id: {listing_id}"

    db.unhide_listing(listing_id)
    return True, f"Restored listing visibility: {listing_id} ({listing.get('title', '')})"


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        print("Usage: python scripts/unhide_listing.py <listing_id>")
        return 1

    ok, message = restore_listing(sys.argv[1].strip())
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
