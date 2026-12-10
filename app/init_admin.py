from __future__ import annotations

import os

from sqlalchemy import select

from .auth import hash_password
from .main import create_app
from .models import User


def main() -> None:
    username = os.environ.get("PLANT_CARE_ADMIN_USERNAME", "admin")
    password = os.environ.get("PLANT_CARE_ADMIN_PASSWORD")
    if not password or len(password) < 8:
        raise SystemExit("set PLANT_CARE_ADMIN_PASSWORD to at least 8 characters")

    app = create_app(os.environ.get("PLANT_CARE_DB_URL"))
    with app.state.session_factory() as db:
        existing = db.scalar(select(User).where(User.username == username))
        if existing is not None:
            raise SystemExit(f"user already exists: {username}")
        db.add(
            User(
                username=username,
                password_hash=hash_password(password),
                role="admin",
            )
        )
        db.commit()
    print(f"created admin user: {username}")


if __name__ == "__main__":
    main()
