import os
from app.db import SessionLocal
from app.models import User, Role
from app.security import hash_password

email = os.environ.get("ADMIN_EMAIL")
password = os.environ.get("ADMIN_PASSWORD")
name = os.environ.get("ADMIN_NAME", "Platform Admin")
if not email or not password or len(password) < 14:
    raise SystemExit("Set ADMIN_EMAIL and ADMIN_PASSWORD (minimum 14 chars) in the environment.")
db = SessionLocal()
try:
    existing = db.query(User).filter(User.email == email.lower()).first()
    if existing:
        raise SystemExit("That email already exists; no account changed.")
    db.add(User(full_name=name, email=email.lower(), password_hash=hash_password(password), role=Role.admin))
    db.commit()
    print(f"Admin created: {email}")
finally:
    db.close()
