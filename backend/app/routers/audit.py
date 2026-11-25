"""
Audit Router — Endpoints for Seasonal Water Efficiency & Sustainability Audit Report Generator.
Story 20 (GitHub Issue #87).

Sub-Issues:
- 20.1 (#89): Water Use Efficiency (WUE) and Carbon Offset Formulas.
- 20.2 (#90): SHA-256 Cryptographic Data Integrity Hasher.
- 20.3 (#92): Automated PDF & CSV Report Compilation Pipeline.
- 20.4 (#94): Calculation Validation & Comprehensive Testing.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app import models
from app.auth import require_field_read
from app.services.audit_engine import (
    build_seasonal_audit_report,
    generate_audit_pdf,
    generate_audit_csv,
    SeasonalAuditMetrics,
)

router = APIRouter(prefix="/api/v1/fields", tags=["sustainability-audit"])


class MonthlyAuditResponse(BaseModel):
    month_label: str
    days_count: int
    irrigation_applied_m3: float
    baseline_irrigation_m3: float
    water_saved_m3: float
    rainfall_received_m3: float
    average_vwc_pct: float
    sensor_uptime_pct: float
    energy_saved_kwh: float
    carbon_saved_kg_co2e: float


class AgronomistSignatureResponse(BaseModel):
    agronomist_name: str
    professional_title: str
    organization: str
    license_number: str
    verification_date: str
    audit_status: str
    verification_badge: str


class SeasonalAuditResponse(BaseModel):
    field_id: str
    field_name: str
    crop_type: str
    field_area_ha: float
    season_name: str
    season_start_date: str
    season_end_date: str
    total_season_days: int
    baseline_irrigation_m3: float
    actual_irrigation_m3: float
    water_saved_m3: float
    water_saved_pct: float
    total_rainfall_m3: float
    total_water_received_m3: float
    final_yield_t_per_ha: float
    total_harvest_yield_kg: float
    crop_wue_kg_per_m3: float
    pumping_energy_baseline_kwh: float
    pumping_energy_actual_kwh: float
    pumping_energy_saved_kwh: float
    carbon_offset_kg_co2e: float
    telemetry_uptime_pct: float
    total_telemetry_packets_logged: int
    sha256_integrity_hash: str
    agronomist_signature: AgronomistSignatureResponse
    monthly_breakdown: List[MonthlyAuditResponse]
    compilation_duration_ms: float
    pdf_download_url: str
    csv_download_url: str


@router.get(
    "/{field_id}/audit/seasonal",
    response_model=SeasonalAuditResponse,
    summary="Fetch Seasonal Water Conservation & ESG Sustainability Audit Report",
)
def get_seasonal_audit_report(
    field_id: str,
    yield_override_t_ha: Optional[float] = Query(None, description="Optional harvest yield override in t/ha"),
    db: Session = Depends(get_db),
    _user: models.User = Depends(require_field_read),
):
    """
    Sub-Issue 20.3 — Compiles comprehensive end-of-season Water Use Efficiency (WUE),
    pumping energy conservation, carbon emission reductions, and SHA-256 audit seal.
    """
    # Check if field exists
    field_obj = db.query(models.Field).filter_by(field_id=field_id).first()
    if not field_obj and not field_id.startswith("field-"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field with ID '{field_id}' not found.",
        )

    audit_metrics, _ = build_seasonal_audit_report(
        db=db,
        field_id=field_id,
        override_yield_t_ha=yield_override_t_ha,
    )

    pdf_url = f"/api/v1/fields/{field_id}/audit/seasonal/pdf"
    csv_url = f"/api/v1/fields/{field_id}/audit/seasonal/csv"

    return SeasonalAuditResponse(
        field_id=audit_metrics.field_id,
        field_name=audit_metrics.field_name,
        crop_type=audit_metrics.crop_type,
        field_area_ha=audit_metrics.field_area_ha,
        season_name=audit_metrics.season_name,
        season_start_date=audit_metrics.season_start_date,
        season_end_date=audit_metrics.season_end_date,
        total_season_days=audit_metrics.total_season_days,
        baseline_irrigation_m3=audit_metrics.baseline_irrigation_m3,
        actual_irrigation_m3=audit_metrics.actual_irrigation_m3,
        water_saved_m3=audit_metrics.water_saved_m3,
        water_saved_pct=audit_metrics.water_saved_pct,
        total_rainfall_m3=audit_metrics.total_rainfall_m3,
        total_water_received_m3=audit_metrics.total_water_received_m3,
        final_yield_t_per_ha=audit_metrics.final_yield_t_per_ha,
        total_harvest_yield_kg=audit_metrics.total_harvest_yield_kg,
        crop_wue_kg_per_m3=audit_metrics.crop_wue_kg_per_m3,
        pumping_energy_baseline_kwh=audit_metrics.pumping_energy_baseline_kwh,
        pumping_energy_actual_kwh=audit_metrics.pumping_energy_actual_kwh,
        pumping_energy_saved_kwh=audit_metrics.pumping_energy_saved_kwh,
        carbon_offset_kg_co2e=audit_metrics.carbon_offset_kg_co2e,
        telemetry_uptime_pct=audit_metrics.telemetry_uptime_pct,
        total_telemetry_packets_logged=audit_metrics.total_telemetry_packets_logged,
        sha256_integrity_hash=audit_metrics.sha256_integrity_hash,
        agronomist_signature=AgronomistSignatureResponse(
            agronomist_name=audit_metrics.agronomist_signature.agronomist_name,
            professional_title=audit_metrics.agronomist_signature.professional_title,
            organization=audit_metrics.agronomist_signature.organization,
            license_number=audit_metrics.agronomist_signature.license_number,
            verification_date=audit_metrics.agronomist_signature.verification_date,
            audit_status=audit_metrics.agronomist_signature.audit_status,
            verification_badge=audit_metrics.agronomist_signature.verification_badge,
        ),
        monthly_breakdown=[
            MonthlyAuditResponse(
                month_label=m.month_label,
                days_count=m.days_count,
                irrigation_applied_m3=m.irrigation_applied_m3,
                baseline_irrigation_m3=m.baseline_irrigation_m3,
                water_saved_m3=m.water_saved_m3,
                rainfall_received_m3=m.rainfall_received_m3,
                average_vwc_pct=m.average_vwc_pct,
                sensor_uptime_pct=m.sensor_uptime_pct,
                energy_saved_kwh=m.energy_saved_kwh,
                carbon_saved_kg_co2e=m.carbon_saved_kg_co2e,
            )
            for m in audit_metrics.monthly_breakdown
        ],
        compilation_duration_ms=audit_metrics.compilation_duration_ms,
        pdf_download_url=pdf_url,
        csv_download_url=csv_url,
    )


@router.get(
    "/{field_id}/audit/seasonal/pdf",
    summary="Download Formatted PDF Audit Certificate",
)
def download_seasonal_audit_pdf(
    field_id: str,
    yield_override_t_ha: Optional[float] = Query(None, description="Optional harvest yield override in t/ha"),
    db: Session = Depends(get_db),
    _user: models.User = Depends(require_field_read),
):
    """
    Sub-Issue 20.3 — Generates and streams official ReportLab PDF audit document.
    """
    audit_metrics, _ = build_seasonal_audit_report(
        db=db,
        field_id=field_id,
        override_yield_t_ha=yield_override_t_ha,
    )
    pdf_bytes = generate_audit_pdf(audit_metrics)
    filename = f"sustainability_audit_{field_id}_{audit_metrics.season_start_date[:4]}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Audit-SHA256": audit_metrics.sha256_integrity_hash,
        },
    )


@router.get(
    "/{field_id}/audit/seasonal/csv",
    summary="Download Raw CSV Audit Data Archive",
)
def download_seasonal_audit_csv(
    field_id: str,
    yield_override_t_ha: Optional[float] = Query(None, description="Optional harvest yield override in t/ha"),
    db: Session = Depends(get_db),
    _user: models.User = Depends(require_field_read),
):
    """
    Sub-Issue 20.3 — Generates and streams daily CSV dataset for raw data verification.
    """
    audit_metrics, daily_records = build_seasonal_audit_report(
        db=db,
        field_id=field_id,
        override_yield_t_ha=yield_override_t_ha,
    )
    csv_content = generate_audit_csv(audit_metrics, daily_records)
    filename = f"sustainability_audit_data_{field_id}_{audit_metrics.season_start_date[:4]}.csv"

    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Audit-SHA256": audit_metrics.sha256_integrity_hash,
        },
    )
