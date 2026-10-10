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
"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app import crud, schemas

router = APIRouter(prefix="/api/v1/fields/{field_id}/crops", tags=["crop_seasons"])


def _require_field(field_id: str, db: Session) -> None:
    if crud.get_field(db, field_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field '{field_id}' not found.",
        )


@router.post(
    "",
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
    response_model=schemas.CropSeasonOut,
    status_code=status.HTTP_200_OK,
    summary="Get the field's currently active crop season",
)
def get_current_crop_season(field_id: str, db: Session = Depends(get_db)):
    _require_field(field_id, db)
    season = crud.get_active_crop_season(db, field_id)
    if season is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field '{field_id}' has no active crop season.",
        )
    return season


@router.get(
    "/history",
    response_model=List[schemas.CropSeasonOut],
    status_code=status.HTTP_200_OK,
    summary="List all crop seasons for a field, newest first",
)
def get_crop_season_history(field_id: str, db: Session = Depends(get_db)):
    _require_field(field_id, db)
    return crud.list_crop_seasons(db, field_id)


@router.patch(
    "/{season_id}",
    response_model=schemas.CropSeasonOut,
    status_code=status.HTTP_200_OK,
    summary="Change a crop season's status (e.g. complete it at harvest)",
)
def update_crop_season_status(
    field_id: str,
    season_id: int,
    update: schemas.CropSeasonStatusUpdate,
    db: Session = Depends(get_db),
):
    _require_field(field_id, db)
    season = crud.get_crop_season(db, field_id, season_id)
    if season is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Crop season {season_id} not found for field '{field_id}'.",
        )
    current_status = season.status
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
