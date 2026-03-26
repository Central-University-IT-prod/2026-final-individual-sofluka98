import os
import time

from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.staticfiles import StaticFiles
from src.utils import init_db, load_mock, query, timeout_query, SYSTEM_METRICS, logger
from src.users import router as users_router, require_admin
from src.features import router as features_router
from src.experiments import router as experiments_router
from src.events import router as events_router
from src.metrics import router as metrics_router
from src.guardrails import router as guardrails_router
from src.notify import router as notify_router
from src.autopilot import router as autopilot_router

app = FastAPI()


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    SYSTEM_METRICS["total_requests"] += 1
    start_time = time.time()
    try:
        response = await call_next(request)
        if response.status_code >= 500:
            SYSTEM_METRICS["total_5xx_errors"] += 1
        latency = time.time() - start_time
        logger.info(
            "Request processed",
            extra={"request_path": request.url.path, "status_code": response.status_code, "latency": latency},
        )
        return response
    except Exception as e:
        SYSTEM_METRICS["total_5xx_errors"] += 1
        latency = time.time() - start_time
        logger.error(
            f"Request failed: {str(e)}",
            extra={"request_path": request.url.path, "status_code": 500, "latency": latency},
        )
        raise


# Include routers from other modules
app.include_router(users_router)
app.include_router(features_router)
app.include_router(experiments_router)
app.include_router(events_router)
app.include_router(metrics_router)
app.include_router(guardrails_router)
app.include_router(notify_router)
app.include_router(autopilot_router)

init_db()
load_mock()

if os.path.isdir("ui/dist"):
    app.mount("/insights", StaticFiles(directory="ui/dist", html=True), name="insights")


@app.get("/health")
def health():
    """Liveness probe."""
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Readiness probe."""
    try:
        query("SELECT 1")
        return {"status": "ok"}
    except Exception:
        raise HTTPException(503, "Database not ready")


@app.get("/sql", dependencies=[Depends(require_admin)])
def get_query(filter_sql: str):
    """Admin only: Arbitrary SQL filter on database."""
    try:
        return timeout_query(filter_sql, read_only=True)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, str(e))
