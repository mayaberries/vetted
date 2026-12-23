from fastapi import APIRouter, Request, Response, status

from app.db.tasks import ping
from app.models.health.health import CheckStatus, Liveness, OverallStatus, Readiness

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=Liveness, name="health:live")
async def live() -> Liveness:
    """For deciding whether to restart the process: checks nothing else."""
    return Liveness()


@router.get(
    "/ready",
    response_model=Readiness,
    name="health:ready",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": Readiness}},
)
async def ready(request: Request, response: Response) -> Readiness:
    """For deciding whether to send it traffic: 503 names what's down."""
    if await ping(request.app):
        return Readiness(status=OverallStatus.ok, checks={"postgres": CheckStatus.ok})
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Readiness(status=OverallStatus.unavailable, checks={"postgres": CheckStatus.unreachable})
