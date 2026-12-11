import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.logging import setup_logger
from app.routers.analyze import router as analyze_router

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
TEMPLATES = ROOT / "templates"

logger = setup_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("app_startup")
    try:
        yield
    finally:
        logger.info("app_shutdown")


app = FastAPI(title="Email Auto Classifier", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


# Health check
@app.get("/healthz")
async def healthz() -> dict[str, bool]:
    return {"ok": True}


# Home (UI)
@app.get("/")
async def home() -> FileResponse:
    return FileResponse(TEMPLATES / "index.html", media_type="text/html")


# API
app.include_router(analyze_router)


# (opcional) access log
@app.middleware("http")
async def access_log(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    start = time.perf_counter()
    resp = await call_next(request)
    dur_ms = int((time.perf_counter() - start) * 1000)
    logger.info(
        "request",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": resp.status_code,
            "duration_ms": dur_ms,
        },
    )
    return resp
