"""Liveness and readiness routes. Readiness reports dependency state without leaking error text."""
import logging
from collections.abc import Awaitable, Callable

from fastapi import APIRouter
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


def health_router(readiness_check: Callable[[], Awaitable[None]], dependency: str = "database") -> APIRouter:
    router = APIRouter(tags=["ops"])

    @router.get("/healthz", summary="Liveness: the process is running")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/readyz", summary="Readiness: required dependencies are reachable")
    async def readyz() -> JSONResponse:
        try:
            await readiness_check()
        except Exception as exc:  # any dependency failure means not ready
            logger.warning("readiness check failed", extra={"reason": type(exc).__name__, "dependency": dependency})
            return JSONResponse({"status": "unavailable", "failed": dependency}, status_code=503)
        return JSONResponse({"status": "ready"})

    return router
