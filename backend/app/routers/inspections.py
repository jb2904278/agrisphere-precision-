"""
ADDED (Story 14, Sub-Issue 14.3 - Field Inspection Notes API):
  POST /api/v1/fields/{field_id}/inspections
    - Only an agronomist ACTIVELY assigned to the field's owner farmer can
      record a note. The author is the token's user (never taken from the body).
    - 201 with the saved note; 422 for an invalid body.
  GET  /api/v1/fields/{field_id}/inspections?limit=&offset=
    - Visible to: the actively assigned agronomist(s), the farmer who owns
      the field, and admins. Notes come back newest inspection first.
  Shared rules (both endpoints):
    - 401: missing / unknown / inactive user token.
    - 404: field doesn't exist (or is inactive).
    - 403: any other user, including an agronomist whose assignment was
      revoked and the owners of other farms. A field with no farm yet has no
      owner, so only admins can read it and no one can write to it.

ADDED (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
  - Role checks use User.has_role() (roles now live in user_roles).
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app import crud, models, schemas
from app.auth import verify_user_token
from app.database import get_db

router = APIRouter(prefix="/api/v1/fields/{field_id}/inspections", tags=["field_inspections"])


def _get_active_field(db: Session, field_id: str) -> models.Field:
    field = crud.get_field(db, field_id)
    if field is None or not field.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Field '{field_id}' not found.")
    return field


def _forbidden(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def _is_assigned_agronomist(db: Session, user: models.User, owner_id) -> bool:
    return (
        user.has_role("agronomist")
        and owner_id is not None
        and crud.is_actively_assigned(db, user.id, owner_id)
    )


def _to_out(note: models.FieldInspectionNote, author_name: str) -> schemas.InspectionNoteOut:
    return schemas.InspectionNoteOut(
        id=note.id,
        field_id=note.field_id,
        agronomist_user_id=note.agronomist_user_id,
        agronomist_name=author_name,
        inspected_at=note.inspected_at,
        observations=note.observations,
        pest_severity=note.pest_severity,
        disease_severity=note.disease_severity,
        pest_name=note.pest_name,
        disease_name=note.disease_name,
        recommended_actions=note.recommended_actions,
        growth_stage_observed=note.growth_stage_observed,
        created_at=note.created_at,
    )


@router.post(
    "",
    response_model=schemas.InspectionNoteOut,
    status_code=status.HTTP_201_CREATED,
    summary="Record a field inspection note (assigned agronomist only)",
)
def create_inspection(
    field_id: str,
    note_in: schemas.InspectionNoteCreate,
    user: models.User = Depends(verify_user_token),
    db: Session = Depends(get_db),
):
    field = _get_active_field(db, field_id)
    if not user.has_role("agronomist"):
        raise _forbidden("Only agronomists can record inspection notes")
    if not _is_assigned_agronomist(db, user, crud.get_field_owner_id(db, field)):
        raise _forbidden("You are not assigned to this field's farmer")

    note = crud.create_inspection_note(db, field.field_id, user.id, note_in)
    return _to_out(note, user.full_name)


@router.get(
    "",
    response_model=List[schemas.InspectionNoteOut],
    summary="List a field's inspection notes (assigned agronomist, owner farmer, or admin)",
)
def list_inspections(
    field_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: models.User = Depends(verify_user_token),
    db: Session = Depends(get_db),
):
    field = _get_active_field(db, field_id)
    owner_id = crud.get_field_owner_id(db, field)

    allowed = (
        user.has_role("admin")
        or (user.has_role("farmer") and owner_id is not None and user.id == owner_id)
        or _is_assigned_agronomist(db, user, owner_id)
    )
    if not allowed:
        raise _forbidden("You do not have access to this field's inspection notes")

    rows = crud.list_inspection_notes(db, field.field_id, limit=limit, offset=offset)
    return [_to_out(note, author_name) for note, author_name in rows]
