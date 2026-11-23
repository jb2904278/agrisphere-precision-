"""
Crop Seasons Router — planting cycles per field.

ADDED (Story 12, Crop Season APIs):
  - POST /api/v1/fields/{field_id}/crops: start/record a crop season.
    201 on success, 404 if the field doesn't exist, 409 if the field already
    has an active season, 422 for an unsupported crop or harvest date that
    isn't after the planting date.
  - GET /api/v1/fields/{field_id}/crops/current: the field's active season
    (404 if the field doesn't exist or has no active season).
  - GET /api/v1/fields/{field_id}/crops/history: every season for the field,
    newest planting first (empty list if none).

ADDED (Story 12, Sub-Issue 12.4 — Crop Cycle Tests):
  - PATCH /api/v1/fields/{field_id}/crops/{season_id}: change a season's
    status, e.g. active -> completed at harvest. 200 on success, 404 if the
    field or season doesn't exist, 409 for a disallowed transition or when
    activating while another season is active.

FIXES (Story 12):
  - [Harvest with yield] POST /api/v1/fields/{field_id}/crops/{season_id}/harvest:
    marks an active season as harvested (status -> completed) with
    actual_harvest_date and final_yield_t_per_ha. 200 on success, 404 for an
    unknown field/season, 409 if the season isn't active, 422 for a harvest
    date on/before planting or in the future, or a yield outside 0-200 t/ha.
  - PATCH to "completed" now returns 409 pointing to the harvest endpoint,
    so a season can't be completed without its yield.
  - [Growth stage endpoint] GET .../crops/current now also returns
    `growth_stage`: the phenological stage ("Initial", "Crop Development",
    "Mid-Season", "Late Season"), day of season, stage progress and Kc,
    computed for today or for an optional `on_date` query parameter.
  - [History of completed seasons] GET .../crops/history now returns only
    past COMPLETED seasons by default, newest harvest first. Optional
    `?status=` (planned, active, completed, cancelled, all) lists others.

ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  Every endpoint needs a logged-in user (401 otherwise) and the right role
  (403 otherwise, e.g. buyers). Reads: owner farmer, assigned agronomist or
  admin. Writes: owner farmer or admin. Fleet-wide tools: admin only.
  Guards: require_field_read, require_field_write (app/auth.py).
"""
from app.auth import require_field_read, require_field_write
from datetime import date
from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app import crud, schemas
from app.services.crop_phenology import growth_stage_for_season

router = APIRouter(prefix="/api/v1/fields/{field_id}/crops", tags=["crop_seasons"])


def _require_field(field_id: str, db: Session) -> None:
    if crud.get_field(db, field_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field '{field_id}' not found.",
        )


def _require_season(field_id: str, season_id: int, db: Session):
    _require_field(field_id, db)
    season = crud.get_crop_season(db, field_id, season_id)
    if season is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Crop season {season_id} not found for field '{field_id}'.",
        )
    return season


@router.post(
    "",
    dependencies=[Depends(require_field_write)],
    response_model=schemas.CropSeasonOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a crop season (planting cycle) for a field",
)
def create_crop_season(field_id: str, season_in: schemas.CropSeasonCreate, db: Session = Depends(get_db)):
    _require_field(field_id, db)
    try:
        return crud.create_crop_season(db, field_id, season_in)
    except crud.ActiveSeasonConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Field '{field_id}' already has an active crop season. "
                   "Complete or cancel it before activating a new one.",
        )


@router.get(
    "/current",
    dependencies=[Depends(require_field_read)],
    response_model=schemas.CropSeasonCurrentOut,
    status_code=status.HTTP_200_OK,
    summary="Get the field's active crop season and its current growth stage",
)
def get_current_crop_season(
    field_id: str,
    on_date: Optional[date] = Query(None, description="Date to compute the growth stage for (default: today)"),
    db: Session = Depends(get_db),
):
    _require_field(field_id, db)
    season = crud.get_active_crop_season(db, field_id)
    if season is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field '{field_id}' has no active crop season.",
        )
    stage = growth_stage_for_season(season, on_date or date.today())
    return {
        **schemas.CropSeasonOut.model_validate(season).model_dump(),
        "growth_stage": schemas.GrowthStageOut.model_validate(stage),
    }


@router.get(
    "/history",
    dependencies=[Depends(require_field_read)],
    response_model=List[schemas.CropSeasonOut],
    status_code=status.HTTP_200_OK,
    summary="List a field's past completed crop seasons, newest harvest first",
)
def get_crop_season_history(
    field_id: str,
    status_filter: Literal["completed", "cancelled", "planned", "active", "all"] = Query(
        "completed", alias="status", description="Which seasons to list (default: completed)",
    ),
    db: Session = Depends(get_db),
):
    _require_field(field_id, db)
    return crud.list_crop_seasons(db, field_id, None if status_filter == "all" else status_filter)


@router.patch(
    "/{season_id}",
    dependencies=[Depends(require_field_write)],
    response_model=schemas.CropSeasonOut,
    status_code=status.HTTP_200_OK,
    summary="Change a crop season's status (activate or cancel)",
)
def update_crop_season_status(
    field_id: str,
    season_id: int,
    update: schemas.CropSeasonStatusUpdate,
    db: Session = Depends(get_db),
):
    season = _require_season(field_id, season_id, db)
    current_status = season.status
    if update.status == "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Use POST /api/v1/fields/{field_id}/crops/{season_id}/harvest "
                   "to complete a season with its harvest date and yield.",
        )
    try:
        return crud.update_crop_season_status(db, season, update.status)
    except crud.InvalidSeasonTransition:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot change a '{current_status}' season to '{update.status}'.",
        )
    except crud.ActiveSeasonConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Field '{field_id}' already has an active crop season. "
                   "Complete or cancel it before activating another.",
        )


@router.post(
    "/{season_id}/harvest",
    dependencies=[Depends(require_field_write)],
    response_model=schemas.CropSeasonOut,
    status_code=status.HTTP_200_OK,
    summary="Mark an active crop season as harvested, recording date and final yield",
)
def harvest_crop_season(
    field_id: str,
    season_id: int,
    harvest_in: schemas.CropSeasonHarvest,
    db: Session = Depends(get_db),
):
    season = _require_season(field_id, season_id, db)
    current_status = season.status
    try:
        return crud.harvest_crop_season(db, season, harvest_in)
    except crud.InvalidSeasonTransition:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only an active season can be harvested; this season is '{current_status}'.",
        )
    except crud.InvalidHarvestDate as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
