"""Read-only SQLite report for SecondLife AI (never modifies data or prints password_hash)."""

from contextlib import closing
from pathlib import Path
import sqlite3
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db  # noqa: E402


def _connect_readonly(db_path: Path) -> sqlite3.Connection:
    """Open SQLite in strict read-only URI mode."""
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _print_table(title: str, headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> None:
    """Print an aligned ASCII table for a report section."""
    print(f"\n=== {title} ===")
    if not rows:
        print("(none)")
        return
    widths = [
        max(len(headers[i]), *(len(r[i]) for r in rows))
        for i in range(len(headers))
    ]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print(fmt.format(*("-" * w for w in widths)))
    for row in rows:
        print(fmt.format(*row))


def print_report(db_path: Path | None = None) -> int:
    """Print read-only table counts, citizens, partners, last 10 listings, and last 10 offers."""
    resolved = Path(db_path or db.DB_PATH).resolve()
    print(f"SQLite database (read-only): {resolved}")
    if not resolved.is_file():
        print("Database file does not exist.")
        return 1

    with closing(_connect_readonly(resolved)) as conn:
        table_names = [
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        count_rows: list[tuple[str, str]] = []
        for table in table_names:
            escaped = table.replace('"', '""')
            cnt = conn.execute(f'SELECT COUNT(*) FROM "{escaped}"').fetchone()[0]
            count_rows.append((table, str(cnt)))

        citizen_rows = [
            (str(r["id"]), str(r["email"]), str(r["city"] or "-"))
            for r in conn.execute(
                "SELECT id, email, city FROM users WHERE role = 'citizen' ORDER BY created_at ASC, rowid ASC"
            ).fetchall()
        ]

        partner_rows = [
            (
                str(r["org_name"] or "-"),
                str(r["org_type"] or "-"),
                str(r["city"] or "-"),
                "yes" if r["verified"] else "no",
            )
            for r in conn.execute(
                """
                SELECT org_name, org_type, city, verified
                FROM users
                WHERE role = 'partner'
                ORDER BY created_at ASC, rowid ASC
                """
            ).fetchall()
        ]

        listing_rows = [
            (
                str(r["title"]),
                str(r["path"]),
                str(r["status"]),
                str(r["city"]),
            )
            for r in conn.execute(
                """
                SELECT title, path, status, city
                FROM listings
                ORDER BY created_at DESC, rowid DESC
                LIMIT 10
                """
            ).fetchall()
        ]

        offer_rows_raw = conn.execute(
            """
            SELECT
                COALESCE(l.title, '(missing listing)') AS listing_title,
                o.partner_id,
                o.buyer_user_id,
                u.org_name AS partner_org_name,
                u.email AS partner_email,
                b.email AS buyer_email,
                o.status
            FROM offers o
            LEFT JOIN listings l ON o.listing_id = l.id
            LEFT JOIN users u ON o.partner_id = u.id
            LEFT JOIN users b ON o.buyer_user_id = b.id
            ORDER BY o.created_at DESC, o.rowid DESC
            LIMIT 10
            """
        ).fetchall()

        offer_rows: list[tuple[str, str, str]] = []
        for r in offer_rows_raw:
            if r["partner_id"]:
                actor = f"partner: {r['partner_org_name'] or r['partner_email'] or r['partner_id']}"
            elif r["buyer_user_id"]:
                actor = f"buyer: {r['buyer_email'] or r['buyer_user_id']}"
            else:
                actor = "unknown"
            offer_rows.append((str(r["listing_title"]), actor, str(r["status"])))

    _print_table("Table Counts", ("table", "rows"), count_rows)
    _print_table("Citizens", ("id", "email", "city"), citizen_rows)
    _print_table("Partners", ("org_name", "org_type", "city", "verified"), partner_rows)
    _print_table("Last 10 Listings", ("title", "path", "status", "city"), listing_rows)
    _print_table("Last 10 Offers", ("listing_title", "buyer_or_partner", "status"), offer_rows)
    return 0


def main() -> int:
    return print_report()


if __name__ == "__main__":
    sys.exit(main())
