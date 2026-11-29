"""
seed_demo_users.py
──────────────────
Creates four demo accounts for the Sprint 4 presentation.
Run from the BTS630 root directory:

    cd "/Users/jayantbhardwaj/Desktop/BSD/Jayant/Seneca/Seventh Sem/BTS630"
    python3 backend/seed_demo_users.py

Idempotent: existing accounts are left untouched.
"""
import sys, os

# Put backend package on the path so we can import app.*
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import engine, SessionLocal
from app.models import Base, User, Role, UserRole, ROLE_DESCRIPTIONS
from app.services.security import hash_password

DEMO_USERS = [
    {"email": "farmer@demo.com",  "full_name": "Demo Farmer",     "role": "farmer",     "password": "Demo1234!"},
    {"email": "agro@demo.com",    "full_name": "Demo Agronomist", "role": "agronomist", "password": "Demo1234!"},
    {"email": "buyer@demo.com",   "full_name": "Demo Buyer",      "role": "buyer",      "password": "Demo1234!"},
    {"email": "admin@demo.com",   "full_name": "Demo Admin",      "role": "admin",      "password": "Demo1234!"},
]

def seed():
    # Ensure tables exist
    Base.metadata.create_all(bind=engine)

    db: Session = SessionLocal()
    try:
        # Ensure all 4 platform roles exist
        for role_name, desc in ROLE_DESCRIPTIONS.items():
            if not db.query(Role).filter(func.lower(Role.name) == role_name).first():
                db.add(Role(name=role_name, description=desc))
        db.commit()

        created = []
        skipped = []
        for spec in DEMO_USERS:
            existing = db.query(User).filter(
                func.lower(User.email) == spec["email"].lower()
            ).first()
            if existing:
                skipped.append(spec["email"])
                continue

            # Find the matching Role row (seeded by the app on startup)
            role_row = db.query(Role).filter(
                func.lower(Role.name) == spec["role"].lower()
            ).first()
            if role_row is None:
                print(f"⚠️  Role '{spec['role']}' not found in DB — run the app once first to seed roles, then re-run this script.")
                continue

            user = User(
                email=spec["email"],
                full_name=spec["full_name"],
                password_hash=hash_password(spec["password"]),
                is_active=True,
            )
            db.add(user)
            db.flush()   # get user.id before commit

            db.add(UserRole(user_id=user.id, role_id=role_row.id, assigned_by=None))
            db.commit()
            created.append(f"{spec['email']} [{spec['role']}]")

        if created:
            print("✅  Created demo accounts:")
            for c in created:
                print(f"      {c}  —  password: Demo1234!")
        if skipped:
            print("ℹ️   Already exist (skipped):")
            for s in skipped:
                print(f"      {s}")

        print("\nDemo credentials summary:")
        print("  farmer@demo.com   / Demo1234!  → role: FARMER")
        print("  agro@demo.com     / Demo1234!  → role: AGRONOMIST")
        print("  buyer@demo.com    / Demo1234!  → role: BUYER")
        print("  admin@demo.com    / Demo1234!  → role: ADMIN")

    finally:
        db.close()

if __name__ == "__main__":
    seed()
