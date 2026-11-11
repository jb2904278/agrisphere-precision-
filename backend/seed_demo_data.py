"""
Demo Data Seeder for BTS630 Capstone Presentation.
Populates SQLite database with comprehensive multi-sprint records:
- Fields & Sensor Devices (healthy + anomaly scenarios)
- Crop Seasons (Corn Mid-Season, Wheat, Tomato)
- ML Crop Yield Predictions & P10/P50/P90 intervals
- Agronomist Consultancy Assignments & Clinical Inspection Notes
- Telemetry Readings with multi-depth soil moisture
"""

import hashlib
from datetime import date, datetime, timedelta, timezone
from app.database import Base, engine, SessionLocal
from app import models

def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # Check if already seeded
        if db.query(models.Field).filter_by(field_id="field-01").first():
            print("Database already contains demo data.")
            return

        now = datetime.now(timezone.utc)
        today = date.today()

        print("Seeding Users & Farms...")
        farmer = models.User(
            email="farmer.john@ontariograins.ca",
            full_name="John Miller",
            role="farmer",
            api_token_hash=hash_token("farmer_token_123"),
        )
        agronomist = models.User(
            email="dr.sarah@agronomyfirst.com",
            full_name="Dr. Sarah Jenkins, P.Ag",
            role="agronomist",
            organization_name="Ontario Agri-Solutions Consulting",
            api_token_hash=hash_token("agronomist_token_456"),
        )
        db.add_all([farmer, agronomist])
        db.flush()

        farm = models.Farm(
            name="Green Valley Corn & Grain Farms",
            owner_user_id=farmer.id,
            location="Guelph, Ontario",
        )
        db.add(farm)
        db.flush()

        # Assignment
        assignment = models.AgronomistClientAssignment(
            agronomist_user_id=agronomist.id,
            farmer_user_id=farmer.id,
        )
        db.add(assignment)

        print("Seeding Fields...")
        field1 = models.Field(
            field_id="field-01",
            farm_id=farm.id,
            name="North Parcel - Pioneer Hybrid Corn",
            crop_type="corn",
            growth_stage="mid_season",
            soil_type="loam",
            area_hectares=50.0,
            field_capacity=32.0,
            wilting_point=14.0,
            root_depth_m=0.6,
            mad_depletion_fraction=0.50,
            irrigation_flow_rate_lph=90000.0,
            application_efficiency=0.88,
        )
        field2 = models.Field(
            field_id="field-02",
            farm_id=farm.id,
            name="South Meadow - Spring Wheat",
            crop_type="wheat",
            growth_stage="development",
            soil_type="sandy_loam",
            area_hectares=35.0,
            field_capacity=28.0,
            wilting_point=12.0,
            root_depth_m=0.5,
            mad_depletion_fraction=0.45,
            irrigation_flow_rate_lph=72000.0,
            application_efficiency=0.85,
        )
        field3 = models.Field(
            field_id="field-03",
            farm_id=farm.id,
            name="East Orchard - Processing Tomato",
            crop_type="tomato",
            growth_stage="development",
            soil_type="clay_loam",
            area_hectares=15.0,
            field_capacity=35.0,
            wilting_point=16.0,
            root_depth_m=0.45,
            mad_depletion_fraction=0.40,
            irrigation_flow_rate_lph=48000.0,
            application_efficiency=0.90,
        )
        db.add_all([field1, field2, field3])
        db.flush()

        print("Seeding Sensors & Telemetry...")
        dev1 = models.SensorDevice(
            device_id="probe-corn-01",
            field_id=field1.field_id,
            bearer_token_hash=hash_token("dev_token_01"),
            is_active=True,
            health_index=98.5,
            battery_health_status="NORMAL",
            estimated_battery_days_remaining=185.0,
        )
        dev2 = models.SensorDevice(
            device_id="probe-wheat-02",
            field_id=field2.field_id,
            bearer_token_hash=hash_token("dev_token_02"),
            is_active=True,
            health_index=92.0,
            battery_health_status="NORMAL",
            estimated_battery_days_remaining=140.0,
        )
        dev3 = models.SensorDevice(
            device_id="probe-tomato-03",
            field_id=field3.field_id,
            bearer_token_hash=hash_token("dev_token_03"),
            is_active=True,
            health_index=96.0,
            battery_health_status="NORMAL",
            estimated_battery_days_remaining=210.0,
        )
        db.add_all([dev1, dev2, dev3])
        db.flush()

        # Telemetry history for field-01 (past 48 hours)
        for h in range(48, 0, -1):
            ts = now - timedelta(hours=h)
            reading = models.TelemetryReading(
                device_id=dev1.device_id,
                timestamp=ts,
                field_id=field1.field_id,
                moisture_10cm=round(24.5 + (h % 5) * 0.4, 1),
                moisture_30cm=round(27.0 + (h % 3) * 0.3, 1),
                moisture_60cm=round(29.2 + (h % 2) * 0.2, 1),
                soil_temperature_c=round(18.5 + (h % 4) * 0.5, 1),
                battery_voltage=round(3.95 - (48 - h) * 0.001, 3),
                is_quarantined=False,
            )
            db.add(reading)

        print("Seeding Crop Seasons (Sprint 2)...")
        # Active corn season on Day 60 (Mid-Season, peak Kc 1.20)
        planting_corn = today - timedelta(days=60)
        expected_harvest_corn = planting_corn + timedelta(days=140)
        season_corn = models.CropSeason(
            field_id=field1.field_id,
            crop_type="corn",
            planting_date=planting_corn,
            expected_harvest_date=expected_harvest_corn,
            status="active",
        )
        # Completed past wheat season
        past_planting_wheat = today - timedelta(days=400)
        past_harvest_wheat = today - timedelta(days=265)
        past_season_wheat = models.CropSeason(
            field_id=field2.field_id,
            crop_type="wheat",
            planting_date=past_planting_wheat,
            expected_harvest_date=past_harvest_wheat,
            actual_harvest_date=past_harvest_wheat,
            final_yield_t_per_ha=4.85,
            status="completed",
        )
        # Active tomato season
        planting_tomato = today - timedelta(days=35)
        season_tomato = models.CropSeason(
            field_id=field3.field_id,
            crop_type="tomato",
            planting_date=planting_tomato,
            expected_harvest_date=planting_tomato + timedelta(days=130),
            status="active",
        )
        db.add_all([season_corn, past_season_wheat, season_tomato])

        print("Seeding ML Crop Yield Predictions (Sprint 3 Story 7)...")
        forecast_corn = models.CropYieldForecast(
            field_id=field1.field_id,
            forecast_date=now,
            crop_type="corn",
            predicted_yield_t_per_ha=9.82,
            yield_p10_t_per_ha=8.41,
            yield_p50_t_per_ha=9.82,
            yield_p90_t_per_ha=11.15,
            total_tonnage_p10=420.5,
            total_tonnage_p50=491.0,
            total_tonnage_p90=557.5,
            harvest_window_start_date=today + timedelta(days=45),
            harvest_window_end_date=today + timedelta(days=51),
            estimated_maturity_date=today + timedelta(days=48),
            accumulated_gdd=890.5,
            target_maturity_gdd=1450.0,
            drought_stress_index=0.12,
            inference_latency_ms=18.4,
        )
        db.add(forecast_corn)

        print("Seeding Clinical Field Inspection Notes (Sprint 3 Story 14)...")
        note1 = models.FieldInspectionNote(
            field_id=field1.field_id,
            agronomist_user_id=agronomist.id,
            inspected_at=now - timedelta(days=2),
            growth_stage_observed="mid_season",
            pest_severity=2,
            disease_severity=1,
            pest_name="Japanese beetle",
            disease_name="None",
            observations="Corn tassels emerging cleanly. Minor Japanese beetle presence below economic threshold. No sign of Northern Corn Leaf Blight.",
            recommended_actions="Maintain scheduled FAO-56 irrigation recommendation. Re-check pest count in 10 days.",
        )
        note2 = models.FieldInspectionNote(
            field_id=field3.field_id,
            agronomist_user_id=agronomist.id,
            inspected_at=now - timedelta(days=1),
            growth_stage_observed="development",
            pest_severity=4,
            disease_severity=3,
            pest_name="Two-spotted spider mite",
            disease_name="Early blight (Alternaria solani)",
            observations="Localized early blight lesions observed on lower leaves of row 4-7. Spider mites detected on underside of foliage.",
            recommended_actions="Urgent: Apply protective copper hydroxide fungicide and miticide within 48 hours. Ensure root zone depth reaches 25% moisture.",
        )
        db.add_all([note1, note2])

        db.commit()
        print("✅ Demo database successfully seeded with all Sprint 1, 2, and 3 data!")

    except Exception as e:
        db.rollback()
        print(f"Error seeding data: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed()
