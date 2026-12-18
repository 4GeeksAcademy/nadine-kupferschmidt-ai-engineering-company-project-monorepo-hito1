import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi_cache import FastAPICache
from fastapi_cache.backends.inmemory import InMemoryBackend

from auth.models import MessageResponse
from inventory.database import create_db_and_tables
from routes.auth import auth_router
from routes.incident_manager import router as incident_manager_router
from routes.incidents import router as incidents_router
from routes.inventory import inventory_router
from routes.profiles import profiles_router
from routes.suppliers import router as suppliers_router
from routes.telemetry import telemetry_router
from routes.users import users_router


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Crea las tablas de inventario en Supabase al arrancar (solo para desarrollo; en producción se usarían migraciones)
    create_db_and_tables()
    FastAPICache.init(InMemoryBackend(), prefix="brasaland-cache")
    yield


app = FastAPI(title="API central de Brasaland", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)

timing_logger = logging.getLogger("api.timing")
if not timing_logger.handlers:
    timing_logger.addHandler(logging.StreamHandler())
timing_logger.setLevel(logging.INFO)


@app.middleware("http")
async def timing_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration = (time.perf_counter() - start) * 1000  # ms

    timing_logger.info(
        f"{request.method} {request.url.path} → {response.status_code} | {duration:.1f}ms"
    )
    return response


app.include_router(incidents_router)
app.include_router(incident_manager_router)
app.include_router(inventory_router)
app.include_router(suppliers_router)
app.include_router(users_router)
app.include_router(profiles_router)
app.include_router(auth_router)
app.include_router(telemetry_router)


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Error no controlado en %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"message": "Ocurrió un error inesperado. Inténtalo de nuevo más tarde."},
    )


@app.get("/", response_model=MessageResponse)
def health_check() -> MessageResponse:
    return MessageResponse(message="La API está funcionando.")