import time
import uuid
import json
import logging
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from app.ingestion import router as ingest_router
from app.metrics import router as metrics_router
from app.anomalies import router as anomalies_router
from app.health import router as health_router

# Setup structured logging JSON layout as required by Part C
logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger("store_intelligence")

app = FastAPI(
    title="Apex Store Intelligence API Ecosystem", 
    version="2.0.0"
)

@app.middleware("http")
async def operational_telemetry_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-ID", str(uuid.uuid4()))
    start_time = time.time()
    
    response = await call_next(request)
    
    # Calculate performance duration metrics
    latency_ms = int((time.time() - start_time) * 1000)
    
    # Extract structural route patterns safely to avoid path-variable leaks
    route_path = request.scope.get("route").path if request.scope.get("route") else request.url.path
    
    log_payload = {
        "trace_id": trace_id,
        "store_id": request.path_params.get("id"),
        "endpoint": str(route_path),
        "latency_ms": latency_ms,
        "status_code": response.status_code
    }
    
    # Append transaction volume tracking exclusively on operational ingestion routes
    if "/events/ingest" in str(request.url.path):
        log_payload["event_count"] = response.headers.get("X-Ingested-Count", "0")
        
    logger.info(json.dumps(log_payload))
    response.headers["X-Trace-ID"] = trace_id
    return response

@app.exception_handler(Exception)
async def production_fault_mask_handler(request: Request, exc: Exception):
    """Graceful degradation fallback preventing stack trace leaks (Part C)."""
    return JSONResponse(
        status_code=503,
        content={
            "status": "SERVICE_UNAVAILABLE",
            "message": "The system encountered an unhandled infrastructure or datastore fault."
        }
    )

# Include core sub-routers cleanly
app.include_router(ingest_router)
app.include_router(metrics_router)
app.include_router(anomalies_router)
app.include_router(health_router)
app.mount("/", StaticFiles(directory="dashboard", html=True), name="dashboard")
