"""
ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
System-management endpoints. Admin role only: 401 without a valid token,
403 for every other role (e.g. a farmer calling /api/v1/admin).
  GET /api/v1/admin/users
    - Every user with their roles.
  PUT /api/v1/admin/users/{user_id}/roles   body: {"roles": ["farmer", ...]}
    - Replaces the user's roles (1-4 unique names) and records which admin
      assigned them. 404 unknown user; 409 if an admin tries to remove their
      own admin role (so the system can't lose its last admin by accident).
    - Audited as "user.role_change"; the old roles are added to the audit
      entry's details.
"""
import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app import crud, models, schemas
from app.auth import RoleName, require_admin
from app.database import get_db

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


def _out(user: models.User) -> schemas.UserAdminOut:
    return schemas.UserAdminOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        organization_name=user.organization_name,
        is_active=user.is_active,
        roles=sorted(user.role_names),
        last_login_at=user.last_login_at,
    )


@router.get("/users", response_model=List[schemas.UserAdminOut], summary="List users and their roles")
def list_users(_admin: models.User = Depends(require_admin), db: Session = Depends(get_db)):
    return [_out(u) for u in db.query(models.User).order_by(models.User.email).all()]


@router.put(
    "/users/{user_id}/roles",
    response_model=schemas.UserAdminOut,
    summary="Replace a user's roles",
    name="user.role_change",
)
def change_user_roles(
    user_id: uuid.UUID,
    body: schemas.UserRolesUpdate,
    request: Request,
    admin: models.User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == admin.id and RoleName.ADMIN.value not in body.roles:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admins cannot remove their own admin role",
        )

    before = sorted(user.role_names)
    crud.set_user_roles(db, user, body.roles, assigned_by=admin.id)
    request.state.audit_details = {"roles_before": before, "roles_after": sorted(body.roles)}
    return _out(user)
