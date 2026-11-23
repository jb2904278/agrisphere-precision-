"""
ADDED (Story 5, Sub-Issue 5.5 - Password Complexity Policy & Buyer Market Data):
Anonymized regional market data for buyers (Story 5: "Buyer accesses
anonymized regional market data").

  GET /api/v1/market/regional-summary?crop_type=&region=
    Roles: buyer, admin (farmers / agronomists get 403, no token 401).
    One row per (region, crop):
      - farm_count, field_count, total_area_ha
      - forecast_field_count, avg_predicted_yield_t_per_ha (area-weighted
        over each field's latest yield forecast), expected_tonnage_p50
      - harvest_window_start / harvest_window_end (earliest / latest)
    Region = the farm's location (blank -> "Unspecified"). The crop is the
    latest forecast's crop, else the field's crop. Only active fields that
    belong to a farm are counted.

  Anonymity
    - No field ids, field or farm names, owners, coordinates or per-field
      numbers ever appear in the response.
    - A group backed by fewer than MIN_FARMERS_PER_GROUP distinct farmers is
      left out (counted in suppressed_groups), so a buyer can't read one
      farmer's yield from a "region" that only contains them. Counted by
      owner, not farm, so one farmer with several farms can't be singled out.
    - Figures are rounded (area / tonnage 0.1, yield 0.01).
"""
from collections import defaultdict
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models, schemas
from app.auth import RoleName, require_roles
from app.database import get_db

MIN_FARMERS_PER_GROUP = 3
UNSPECIFIED_REGION = "Unspecified"

router = APIRouter(prefix="/api/v1/market", tags=["market"])

require_market_reader = require_roles(
    RoleName.BUYER, RoleName.ADMIN, detail="Market data is available to buyers and admins only",
)


def _region(location: Optional[str]) -> str:
    cleaned = " ".join((location or "").split())
    return cleaned.title() if cleaned else UNSPECIFIED_REGION


def _latest_forecasts(db: Session, field_ids):
    """field_id -> that field's most recent CropYieldForecast."""
    if not field_ids:
        return {}
    newest = (
        db.query(models.CropYieldForecast.field_id,
                 func.max(models.CropYieldForecast.forecast_date).label("latest"))
        .filter(models.CropYieldForecast.field_id.in_(field_ids))
        .group_by(models.CropYieldForecast.field_id)
        .subquery()
    )
    rows = (
        db.query(models.CropYieldForecast)
        .join(newest, (models.CropYieldForecast.field_id == newest.c.field_id)
              & (models.CropYieldForecast.forecast_date == newest.c.latest))
        .order_by(models.CropYieldForecast.id)
        .all()
    )
    return {row.field_id: row for row in rows}   # ties: highest id wins


@router.get(
    "/regional-summary",
    response_model=schemas.MarketSummaryOut,
    summary="Anonymized crop area / yield / tonnage per region (buyers, admins)",
)
def regional_summary(
    crop_type: Optional[str] = Query(None, max_length=50),
    region: Optional[str] = Query(None, max_length=100),
    _user: models.User = Depends(require_market_reader),
    db: Session = Depends(get_db),
):
    fields = (
        db.query(models.Field, models.Farm)
        .join(models.Farm, models.Field.farm_id == models.Farm.id)
        .filter(models.Field.is_active.is_(True))
        .all()
    )
    forecasts = _latest_forecasts(db, [f.field_id for f, _ in fields])

    groups = defaultdict(lambda: {"owners": set(), "farms": set(), "fields": 0, "area": 0.0,
                                  "fc_area": 0.0, "fc_yield_area": 0.0, "fc_count": 0,
                                  "tonnage": 0.0, "start": None, "end": None})
    for field, farm in fields:
        fc = forecasts.get(field.field_id)
        crop = ((fc.crop_type if fc else field.crop_type) or "unknown").strip().lower()
        key = (_region(farm.location), crop)
        g = groups[key]
        g["owners"].add(farm.owner_user_id)
        g["farms"].add(farm.id)
        g["fields"] += 1
        area = field.area_hectares or 0.0
        g["area"] += area
        if fc:
            g["fc_count"] += 1
            g["fc_area"] += area
            g["fc_yield_area"] += fc.predicted_yield_t_per_ha * area
            g["tonnage"] += fc.total_tonnage_p50
            g["start"] = min(filter(None, [g["start"], fc.harvest_window_start_date]))
            g["end"] = max(filter(None, [g["end"], fc.harvest_window_end_date]))

    wanted_crop = crop_type.strip().lower() if crop_type else None
    wanted_region = _region(region) if region else None

    rows, suppressed = [], 0
    for (reg, crop), g in sorted(groups.items()):
        if (wanted_crop and crop != wanted_crop) or (wanted_region and reg != wanted_region):
            continue
        if len(g["owners"]) < MIN_FARMERS_PER_GROUP:
            suppressed += 1
            continue
        has_fc = g["fc_count"] > 0
        rows.append(schemas.MarketRegionRow(
            region=reg,
            crop_type=crop,
            farm_count=len(g["farms"]),
            field_count=g["fields"],
            total_area_ha=round(g["area"], 1),
            forecast_field_count=g["fc_count"],
            avg_predicted_yield_t_per_ha=(round(g["fc_yield_area"] / g["fc_area"], 2)
                                          if has_fc and g["fc_area"] > 0 else None),
            expected_tonnage_p50=round(g["tonnage"], 1) if has_fc else None,
            harvest_window_start=g["start"],
            harvest_window_end=g["end"],
        ))

    return schemas.MarketSummaryOut(
        generated_at=datetime.now(timezone.utc),
        min_farmers_per_group=MIN_FARMERS_PER_GROUP,
        suppressed_groups=suppressed,
        regions=rows,
    )
