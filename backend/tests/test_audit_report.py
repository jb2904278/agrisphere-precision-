"""
Unit & Integration Test Suite for Story 20 (GitHub Issue #87) — Seasonal Water Efficiency & Sustainability Audit Report.

Sub-Issues:
- 20.1 (#89): Water Use Efficiency (WUE) and Carbon Offset Formulas.
- 20.2 (#90): SHA-256 Cryptographic Data Integrity Hasher.
- 20.3 (#92): Automated PDF & CSV Report Compilation Pipeline.
- 20.4 (#94): Calculation Validation & Comprehensive Testing.

Testing Criteria Covered:
1. Math test: Water Use Efficiency correctly evaluates ratio of harvest yield to total water received.
2. Sustainability test: Carbon reduction accurately computes kg CO2e avoided from pumping kilowatt-hours saved.
3. Cryptography test: SHA-256 checksum is deterministic and changes if any underlying telemetry record is modified.
4. Export test: PDF generation pipeline produces valid non-empty document with embedded audit tables.
5. Data test: CSV export contains complete daily water application, rain, and soil moisture columns.
6. Performance test: Seasonal summary and document export completes in under 3.0 seconds.
7. REST API test: FastAPI endpoints for JSON, PDF, and CSV return HTTP 200 with appropriate content headers.
"""

from datetime import date, datetime, timedelta, timezone
import io
import time
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import get_db, Base, engine, SessionLocal
from app import models
from app.services.audit_engine import (
    compute_water_saved,
    compute_wue,
    compute_pumping_energy,
    compute_carbon_offset,
    compute_telemetry_sha256_checksum,
    build_seasonal_audit_report,
    generate_audit_pdf,
    generate_audit_csv,
    GRID_CARBON_INTENSITY_FACTOR,
    DEFAULT_PUMP_KWH_PER_M3,
)

client = TestClient(app)


# ---------------------------------------------------------------------------
# Test 1: Math Test — Water Use Efficiency (WUE)
# ---------------------------------------------------------------------------

def test_water_use_efficiency_math():
    """
    Testing Criterion 1:
    Water Use Efficiency correctly evaluates ratio of harvest yield (kg) to total water received (m³).
    Formula: WUE = Harvest Yield (kg) / Total Water Received (m³).
    """
    # Case A: 500,000 kg harvest yield with 250,000 m³ water consumed -> 2.00 kg/m³
    wue_a = compute_wue(harvest_yield_kg=500000.0, total_water_consumed_m3=250000.0)
    assert wue_a == 2.0
    assert isinstance(wue_a, float)

    # Case B: 491,000 kg yield with 272,778 m³ water consumed -> ~1.80 kg/m³
    wue_b = compute_wue(harvest_yield_kg=491000.0, total_water_consumed_m3=272778.0)
    assert round(wue_b, 2) == 1.80

    # Case C: Zero water edge case returns 0.0 (division by zero guard)
    wue_zero = compute_wue(harvest_yield_kg=50000.0, total_water_consumed_m3=0.0)
    assert wue_zero == 0.0

    # Case D: Water saved calculation
    saved_m3, saved_pct = compute_water_saved(baseline_m3=100000.0, actual_m3=75000.0)
    assert saved_m3 == 25000.0
    assert saved_pct == 25.0


# ---------------------------------------------------------------------------
# Test 2: Sustainability Test — Carbon Reduction Formula
# ---------------------------------------------------------------------------

def test_carbon_reduction_sustainability_formula():
    """
    Testing Criterion 2:
    Carbon reduction accurately computes kg CO2e avoided from pumping kilowatt-hours saved.
    Formula: Carbon Saved = Energy Saved (kWh) * 0.42 kg CO2e/kWh.
    Energy Saved = Water Saved (m³) * 0.40 kWh/m³.
    """
    water_saved_m3 = 50000.0
    energy_saved_kwh = compute_pumping_energy(water_saved_m3, kwh_per_m3=DEFAULT_PUMP_KWH_PER_M3)
    # 50,000 m³ * 0.40 kWh/m³ = 20,000 kWh
    assert energy_saved_kwh == 20000.0

    carbon_saved_kg = compute_carbon_offset(energy_saved_kwh, grid_factor=GRID_CARBON_INTENSITY_FACTOR)
    # 20,000 kWh * 0.42 kg CO2e/kWh = 8,400 kg CO2e
    assert carbon_saved_kg == 8400.0

    # Test zero or negative input handling
    assert compute_carbon_offset(0.0) == 0.0
    assert compute_carbon_offset(-500.0) == 0.0


# ---------------------------------------------------------------------------
# Test 3: Cryptography Test — Deterministic SHA-256 & Mutation Detection
# ---------------------------------------------------------------------------

def test_sha256_cryptographic_checksum_integrity():
    """
    Testing Criterion 3:
    SHA-256 checksum is deterministic and changes if any underlying telemetry record is modified.
    """
    base_records = [
        {
            "timestamp": "2026-05-10T12:00:00Z",
            "device_id": "probe-corn-01",
            "moisture_10cm": 28.5,
            "moisture_30cm": 31.0,
            "moisture_60cm": 33.2,
            "rainfall_mm": 0.0,
            "irrigation_depth_mm": 2.4,
        },
        {
            "timestamp": "2026-05-11T12:00:00Z",
            "device_id": "probe-corn-01",
            "moisture_10cm": 27.8,
            "moisture_30cm": 30.5,
            "moisture_60cm": 33.0,
            "rainfall_mm": 12.5,
            "irrigation_depth_mm": 0.0,
        },
    ]

    # Part A: Determinism — calling hasher multiple times on identical data returns exact same hash
    hash_1 = compute_telemetry_sha256_checksum(base_records)
    hash_2 = compute_telemetry_sha256_checksum(base_records)
    assert len(hash_1) == 64
    assert hash_1 == hash_2

    # Part B: Mutation detection — modifying a single decimal place on one record completely alters hash
    tampered_records = [
        dict(base_records[0]),
        dict(base_records[1]),
    ]
    tampered_records[0]["moisture_10cm"] = 28.6  # Tamper by +0.1%

    tampered_hash = compute_telemetry_sha256_checksum(tampered_records)
    assert tampered_hash != hash_1
    assert len(tampered_hash) == 64

    # Part C: Tampering irrigation volume also breaks hash
    tampered_irrig_records = [
        dict(base_records[0]),
        dict(base_records[1]),
    ]
    tampered_irrig_records[1]["irrigation_depth_mm"] = 5.0
    tampered_irrig_hash = compute_telemetry_sha256_checksum(tampered_irrig_records)
    assert tampered_irrig_hash != hash_1


# ---------------------------------------------------------------------------
# Test 4: Export Test — PDF Generation Pipeline
# ---------------------------------------------------------------------------

def test_pdf_export_pipeline_produces_valid_document():
    """
    Testing Criterion 4:
    PDF generation pipeline produces valid non-empty document with embedded audit tables.
    """
    db = SessionLocal()
    try:
        audit_metrics, _ = build_seasonal_audit_report(db=db, field_id="field-01")
        pdf_bytes = generate_audit_pdf(audit_metrics)

        # PDF binary starts with the standard '%PDF-' magic header
        assert pdf_bytes.startswith(b"%PDF-")
        assert len(pdf_bytes) > 2000  # Non-trivial styled document
        # Document ends with standard EOF marker
        assert b"%%EOF" in pdf_bytes[-1024:]
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Test 5: Data Test — CSV Export Completeness
# ---------------------------------------------------------------------------

def test_csv_export_contains_complete_daily_columns():
    """
    Testing Criterion 5:
    CSV export contains complete daily water application, rain, and soil moisture columns.
    """
    db = SessionLocal()
    try:
        audit_metrics, daily_records = build_seasonal_audit_report(db=db, field_id="field-01")
        csv_str = generate_audit_csv(audit_metrics, daily_records)

        lines = csv_str.strip().split("\n")
        assert len(lines) > 10

        # Header comments include metadata and checksum
        assert any("SEASONAL WATER CONSERVATION" in l for l in lines)
        assert any(audit_metrics.sha256_integrity_hash in l for l in lines)

        # CSV column header exists and has required columns
        header_line = next(l for l in lines if l.startswith("date,field_id"))
        required_cols = [
            "date",
            "field_id",
            "device_id",
            "moisture_10cm_vwc_pct",
            "moisture_30cm_vwc_pct",
            "moisture_60cm_vwc_pct",
            "rainfall_mm",
            "irrigation_depth_mm",
            "irrigation_applied_m3",
            "baseline_irrigation_m3",
            "water_saved_m3",
        ]
        for col in required_cols:
            assert col in header_line

        # Verify daily rows have valid numeric entries
        data_rows = [l for l in lines if l.strip() and not l.startswith("#") and not l.startswith("date,")]
        assert len(data_rows) >= audit_metrics.total_season_days
        first_row_fields = data_rows[0].split(",")
        assert len(first_row_fields) == len(required_cols)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Test 6: Performance Test — Sub-3-Second Seasonal Export
# ---------------------------------------------------------------------------

def test_seasonal_audit_export_latency_sub_3_seconds():
    """
    Testing Criterion 6 (Acceptance Criterion 6):
    Exports seasonal summary and audit reports in under 3 seconds.
    """
    db = SessionLocal()
    try:
        t0 = time.perf_counter()
        audit_metrics, daily_records = build_seasonal_audit_report(db=db, field_id="field-01")
        pdf_bytes = generate_audit_pdf(audit_metrics)
        csv_str = generate_audit_csv(audit_metrics, daily_records)
        elapsed = time.perf_counter() - t0

        # Must execute in under 3.0 seconds
        assert elapsed < 3.0
        # In practice, ReportLab + python hashing takes ~50-200ms
        assert len(pdf_bytes) > 0
        assert len(csv_str) > 0
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Test 7: REST API Endpoints Integration Test
# ---------------------------------------------------------------------------

def test_audit_api_endpoints_return_200(admin_client):
    """
    Verifies FastAPI router integration:
    - GET /api/v1/fields/field-01/audit/seasonal returns JSON with required fields
    - GET /api/v1/fields/field-01/audit/seasonal/pdf returns application/pdf
    - GET /api/v1/fields/field-01/audit/seasonal/csv returns text/csv
    """
    # 1. JSON Report Endpoint
    resp_json = admin_client.get("/api/v1/fields/field-01/audit/seasonal")
    assert resp_json.status_code == 200
    data = resp_json.json()
    assert data["field_id"] == "field-01"
    assert data["water_saved_m3"] > 0
    assert data["crop_wue_kg_per_m3"] > 0
    assert data["carbon_offset_kg_co2e"] > 0
    assert len(data["sha256_integrity_hash"]) == 64
    assert len(data["monthly_breakdown"]) > 0
    assert "pdf_download_url" in data
    assert "csv_download_url" in data

    # 2. PDF Download Endpoint
    resp_pdf = admin_client.get("/api/v1/fields/field-01/audit/seasonal/pdf")
    assert resp_pdf.status_code == 200
    assert resp_pdf.headers["content-type"] == "application/pdf"
    assert "attachment; filename=" in resp_pdf.headers["content-disposition"]
    assert "X-Audit-SHA256" in resp_pdf.headers
    assert resp_pdf.content.startswith(b"%PDF-")

    # 3. CSV Download Endpoint
    resp_csv = admin_client.get("/api/v1/fields/field-01/audit/seasonal/csv")
    assert resp_csv.status_code == 200
    assert "text/csv" in resp_csv.headers["content-type"]
    assert "attachment; filename=" in resp_csv.headers["content-disposition"]
    assert "X-Audit-SHA256" in resp_csv.headers
    assert b"moisture_10cm_vwc_pct" in resp_csv.content
