from uuid import UUID

from fastapi import APIRouter, Response

from .. import repo
from ..db import connect
from ..errors import AppError
from ..routing.planner import plan_route
from ..schemas import RoutePlan, RoutePlanRequest

router = APIRouter(prefix="/routes", tags=["Routes"])


@router.post("/plans", response_model=RoutePlan, status_code=201,
             summary="Plan up to 3 alternative routes and score them")
def create_plan(body: RoutePlanRequest, response: Response):
    plan = plan_route(body)
    response.headers["Location"] = f"/routes/plans/{plan.plan_id}"
    return plan


@router.get("/plans/{plan_id}", response_model=RoutePlan, summary="Retrieve a stored plan (24 h TTL)")
def get_plan(plan_id: UUID):
    with connect() as conn:
        plan = repo.get_plan(conn, plan_id)
    if plan is None:
        raise AppError(404, "PLAN_NOT_FOUND", "Route plan not found or expired")
    return plan
