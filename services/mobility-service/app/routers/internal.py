import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Path

from .. import repo
from ..config import get_settings
from ..db import connect
from ..errors import AppError
from ..schemas import AlternativeSnapshot


def require_internal_key(x_internal_key: str | None = Header(default=None)) -> None:
    expected = get_settings().internal_api_key
    if not x_internal_key or not hmac.compare_digest(x_internal_key, expected):
        raise AppError(401, "INVALID_INTERNAL_KEY", "Missing or invalid X-Internal-Key")


router = APIRouter(prefix="/internal", tags=["Internal"], dependencies=[Depends(require_internal_key)])


@router.get("/plans/{plan_id}/alternatives/{alt_index}", response_model=AlternativeSnapshot,
            summary="Authoritative metrics of one alternative (called by User Core Service)")
def get_alternative(plan_id: UUID, alt_index: int = Path(ge=0, le=2)):
    with connect() as conn:
        alt = repo.get_alternative(conn, plan_id, alt_index)
    if alt is None:
        raise AppError(404, "PLAN_NOT_FOUND", "Route plan/alternative not found or expired")
    return alt
