"""
Promote an existing user to admin status.

Registration (`POST /auth/register`) deliberately never accepts an
`is_admin` field - allowing self-assigned admin at signup would be a
privilege-escalation vulnerability. Instead, promoting a user to admin
is an out-of-band operation, performed here directly against the
database by someone who already has DB access (e.g. during initial
setup, or by an ops engineer).

Usage:
    python scripts/promote_to_admin.py user@example.com
"""

import sys
from pathlib import Path

# Allow running this script directly (`python scripts/promote_to_admin.py`)
# by ensuring the project root is on sys.path, so `from app...` imports work.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models.user import User  # noqa: E402


def promote_to_admin(email: str) -> None:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email.lower()).first()
        if user is None:
            print(f"No user found with email '{email}'.")
            sys.exit(1)

        if user.is_admin:
            print(f"User '{email}' is already an admin.")
            return

        user.is_admin = True
        db.commit()
        print(f"User '{email}' has been promoted to admin.")
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python scripts/promote_to_admin.py <email>")
        sys.exit(1)

    promote_to_admin(sys.argv[1])
