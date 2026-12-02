"""
seed_demo_users.py
──────────────────
Creates four demo accounts for the Sprint 4 presentation.
Run from the BTS630 root directory:

    cd "/Users/jayantbhardwaj/Desktop/BSD/Jayant/Seneca/Seventh Sem/BTS630"
    python3 backend/seed_demo_users.py

Idempotent: existing accounts are left untouched.
"""
import sys, os, hashlib
from datetime import date, datetime, timedelta, timezone

# Put backend package on the path so we can import app.*
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import engine, SessionLocal
from app.models import (
    Base, User, Role, UserRole, ROLE_DESCRIPTIONS,
    Farm, Field, SensorDevice, TelemetryReading, CropSeason,
    AgronomistClientAssignment, CropYieldForecast,
)
from app.services.security import hash_password


def _sha256(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _seed_demo_farm_data(db: Session) -> None:
    """Idempotently seed demo farm, fields (field-001..003), sensors, telemetry, and crop seasons."""
    farmer = db.query(User).filter(func.lower(User.email) == "farmer@demo.com").first()
    agro = db.query(User).filter(func.lower(User.email) == "agro@demo.com").first()
    if farmer is None:
        return

    farm = db.query(Farm).filter(Farm.owner_user_id == farmer.id).first()
    if farm is None:
        farm = Farm(
            name="Green Valley Demo Farm",
            owner_user_id=farmer.id,
            location="Guelph, Ontario",
        )
        db.add(farm)
        db.flush()

    if agro is not None:
        existing_assign = (
            db.query(AgronomistClientAssignment)
            .filter(
                AgronomistClientAssignment.agronomist_user_id == agro.id,
                AgronomistClientAssignment.farmer_user_id == farmer.id,
            )
            .first()
        )
        if existing_assign is None:
            db.add(AgronomistClientAssignment(
                agronomist_user_id=agro.id,
                farmer_user_id=farmer.id,
            ))

    demo_fields = [
        {
            "field_id": "field-001",
            "name": "North Valley – Corn Field A",
            "area_hectares": 38.0,
            "crop_type": "corn",
            "growth_stage": "mid_season",
            "soil_type": "loam",
            "field_capacity": 32.0,
            "wilting_point": 14.0,
            "root_depth_m": 1.2,
            "mad_depletion_fraction": 0.50,
            "irrigation_flow_rate_lph": 60000.0,
            "application_efficiency": 0.90,
            "probe_id": "probe-001",
            "m10": 24.5, "m30": 26.8, "m60": 29.1,
            "planting_days_ago": 65, "harvest_days_ahead": 55,
        },
        {
            "field_id": "field-002",
            "name": "South Ridge – Wheat Field 4",
            "area_hectares": 24.0,
            "crop_type": "wheat",
            "growth_stage": "development",
            "soil_type": "sandy_loam",
            "field_capacity": 28.0,
            "wilting_point": 12.0,
            "root_depth_m": 0.8,
            "mad_depletion_fraction": 0.55,
            "irrigation_flow_rate_lph": 45000.0,
            "application_efficiency": 0.88,
            "probe_id": "probe-002",
            "m10": 20.4, "m30": 22.9, "m60": 25.0,
            "planting_days_ago": 35, "harvest_days_ahead": 75,
        },
        {
            "field_id": "field-003",
            "name": "East Terrace – Tomato Plot 2",
            "area_hectares": 12.0,
            "crop_type": "tomato",
            "growth_stage": "development",
            "soil_type": "clay_loam",
            "field_capacity": 35.0,
            "wilting_point": 16.0,
            "root_depth_m": 0.6,
            "mad_depletion_fraction": 0.40,
            "irrigation_flow_rate_lph": 30000.0,
            "application_efficiency": 0.92,
            "probe_id": "probe-003",
            "m10": 27.2, "m30": 29.5, "m60": 31.0,
            "planting_days_ago": 40, "harvest_days_ahead": 60,
        },
    ]

    today = date.today()
    now = datetime.now(timezone.utc)

    for spec in demo_fields:
        field = db.query(Field).filter(Field.field_id == spec["field_id"]).first()
        if field is None:
            field = Field(
                field_id=spec["field_id"],
                name=spec["name"],
                area_hectares=spec["area_hectares"],
                crop_type=spec["crop_type"],
                growth_stage=spec["growth_stage"],
                soil_type=spec["soil_type"],
                field_capacity=spec["field_capacity"],
                wilting_point=spec["wilting_point"],
                root_depth_m=spec["root_depth_m"],
                mad_depletion_fraction=spec["mad_depletion_fraction"],
                irrigation_flow_rate_lph=spec["irrigation_flow_rate_lph"],
                application_efficiency=spec["application_efficiency"],
                is_active=True,
                farm_id=farm.id,
            )
            db.add(field)
            db.flush()

        device = db.query(SensorDevice).filter(SensorDevice.device_id == spec["probe_id"]).first()
        if device is None:
            db.add(SensorDevice(
                device_id=spec["probe_id"],
                field_id=spec["field_id"],
                bearer_token_hash=_sha256(f"test_token_{spec['probe_id']}"),
                is_active=True,
                health_index=98.0,
                battery_health_status="NORMAL",
            ))

        has_reading = db.query(TelemetryReading).filter(TelemetryReading.field_id == spec["field_id"]).first()
        if has_reading is None:
            for h in range(4):
                db.add(TelemetryReading(
                    device_id=spec["probe_id"],
                    timestamp=now - timedelta(hours=h),
                    field_id=spec["field_id"],
                    moisture_10cm=round(spec["m10"] + h * 0.2, 1),
                    moisture_30cm=round(spec["m30"] + h * 0.1, 1),
                    moisture_60cm=round(spec["m60"], 1),
                    soil_temperature_c=19.5,
                    battery_voltage=3.9,
                ))

        has_season = db.query(CropSeason).filter(CropSeason.field_id == spec["field_id"]).first()
        if has_season is None:
            db.add(CropSeason(
                field_id=spec["field_id"],
                crop_type=spec["crop_type"],
                planting_date=today - timedelta(days=spec["planting_days_ago"]),
                expected_harvest_date=today + timedelta(days=spec["harvest_days_ahead"]),
                status="active",
            ))

    # Seed 2 additional regional farmers with corn fields in Guelph, Ontario
    # so the Buyer regional summary meets the k=3 farmer anonymity threshold for corn
    # while wheat and tomato remain suppressed (k < 3).
    farmer_role = db.query(Role).filter(func.lower(Role.name) == "farmer").first()
    extra_farmers = [
        ("farmer2@demo.com", "Demo Farmer 2", "Maple Creek Farm", "field-004", "West Meadow – Corn B", 42.0, 10.4),
        ("farmer3@demo.com", "Demo Farmer 3", "Oakridge Grain Co.", "field-005", "Hilltop – Corn C", 30.0, 9.8),
    ]
    corn_forecast_specs = [("field-001", 38.0, 10.1)]

    for email, full_name, farm_name, fid, fname, area_ha, y_tha in extra_farmers:
        fuser = db.query(User).filter(func.lower(User.email) == email).first()
        if fuser is None and farmer_role is not None:
            fuser = User(
                email=email,
                full_name=full_name,
                password_hash=hash_password("Demo1234!"),
                is_active=True,
            )
            db.add(fuser)
            db.flush()
            db.add(UserRole(user_id=fuser.id, role_id=farmer_role.id, assigned_by=None))

        if fuser is not None:
            efarm = db.query(Farm).filter(Farm.owner_user_id == fuser.id).first()
            if efarm is None:
                efarm = Farm(name=farm_name, owner_user_id=fuser.id, location="Guelph, Ontario")
                db.add(efarm)
                db.flush()

            efield = db.query(Field).filter(Field.field_id == fid).first()
            if efield is None:
                db.add(Field(
                    field_id=fid,
                    name=fname,
                    area_hectares=area_ha,
                    crop_type="corn",
                    growth_stage="mid_season",
                    soil_type="loam",
                    field_capacity=32.0,
                    wilting_point=14.0,
                    root_depth_m=1.1,
                    mad_depletion_fraction=0.50,
                    irrigation_flow_rate_lph=55000.0,
                    application_efficiency=0.90,
                    is_active=True,
                    farm_id=efarm.id,
                ))
            corn_forecast_specs.append((fid, area_ha, y_tha))

    db.flush()

    for fid, area_ha, y_tha in corn_forecast_specs:
        has_fc = db.query(CropYieldForecast).filter(CropYieldForecast.field_id == fid).first()
        if has_fc is None:
            p10 = round(y_tha * 0.85, 2)
            p50 = round(y_tha, 2)
            p90 = round(y_tha * 1.12, 2)
            db.add(CropYieldForecast(
                field_id=fid,
                forecast_date=now,
                crop_type="corn",
                predicted_yield_t_per_ha=p50,
                yield_p10_t_per_ha=p10,
                yield_p50_t_per_ha=p50,
                yield_p90_t_per_ha=p90,
                total_tonnage_p10=round(p10 * area_ha, 1),
                total_tonnage_p50=round(p50 * area_ha, 1),
                total_tonnage_p90=round(p90 * area_ha, 1),
                harvest_window_start_date=today + timedelta(days=48),
                harvest_window_end_date=today + timedelta(days=62),
                estimated_maturity_date=today + timedelta(days=55),
                accumulated_gdd=1120.0,
                target_maturity_gdd=1450.0,
                drought_stress_index=0.12,
                inference_latency_ms=14.2,
            ))

    db.commit()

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

        _seed_demo_farm_data(db)

        print("\nDemo credentials summary:")
        print("  farmer@demo.com   / Demo1234!  → role: FARMER")
        print("  agro@demo.com     / Demo1234!  → role: AGRONOMIST")
        print("  buyer@demo.com    / Demo1234!  → role: BUYER")
        print("  admin@demo.com    / Demo1234!  → role: ADMIN")

    finally:
        db.close()

if __name__ == "__main__":
    seed()
