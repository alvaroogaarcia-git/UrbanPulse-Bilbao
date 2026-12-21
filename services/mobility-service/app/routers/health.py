from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .. import repo
from ..config import get_settings
from ..db import connect, ping
from ..schemas import Health

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=Health, summary="Liveness + data freshness")
def health():
    s = get_settings()
    body = {
        "status": "ok",
        "db": "up",
        "routing": "ors" if s.ors_api_key else ("osrm" if s.osrm_enabled else "fallback"),
        "assistant_enabled": bool(s.openai_api_key),
    }
    if not ping():
        body.update(status="degraded", db="down")
        return JSONResponse(status_code=503, content=Health.model_validate(body).model_dump(by_alias=True, mode="json"))
    with connect() as conn:
        body["gbfs_last_success"], _ = repo.last_success(conn, "gbfs")
        body["aq_last_success"], body["aq_last_status"] = repo.last_success(conn, "euskadi_aq")
        body["wikidata_last_success"], _ = repo.last_success(conn, "wikidata")
    return body
