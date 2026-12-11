from __future__ import annotations

import os

from sqlalchemy import select

from app.db import SessionLocal
from app.models.entities import User, Workspace
from app.security import hash_password


def main() -> None:
    email = os.getenv(\"DEMO_USER_EMAIL\", \"demo@driftguard.dev\")
    password = os.getenv(\"DEMO_USER_PASSWORD\", \"demo12345\")
    db = SessionLocal()
    try:
        existing = db.scalar(select(User).where(User.email == email.lower()))
        if existing:
            print(f\"Seed: demo user already exists ({email})\")
            return
        ws = Workspace(name=\"Demo Workspace\")
        db.add(ws)
        db.flush()
        user = User(email=email.lower(), password_hash=hash_password(password), workspace_id=ws.id)
        db.add(user)
        db.commit()
        print(f\"Seed: created demo user {email} / {password}\")
    finally:
        db.close()


if __name__ == \"__main__\":
    main()
