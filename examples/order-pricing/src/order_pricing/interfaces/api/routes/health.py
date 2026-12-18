"""Health probes for load balancers and orchestrators. No auth, no heavy work."""

from fastapi import APIRouter

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", summary="Liveness probe")
def live() -> dict[str, str]:
    """Report that the process is up."""
    return {"status": "ok"}


@router.get("/ready", summary="Readiness probe")
def ready() -> dict[str, str]:
    """Report that the service can take traffic (extend with dependency checks)."""
    return {"status": "ok"}
