"""FastAPI application entry point: wiring only (CORS, routers, error mapping, startup)."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import config, models  # noqa: F401  (models import registers tables on Base)
from .database import Base, SessionLocal, engine
from .routers import misc, tickets
from .seed import seed_if_empty
from .services.errors import InvalidOperation, NotFoundError


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Prototype shortcut: create_all + seed. In production use Alembic migrations instead.
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_if_empty(db)
    yield


app = FastAPI(title="SmartDesk API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(NotFoundError)
async def not_found_handler(_: Request, exc: NotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(InvalidOperation)
async def invalid_operation_handler(_: Request, exc: InvalidOperation):
    # 409 = request is valid but conflicts with the ticket's current state / business rules.
    return JSONResponse(status_code=409, content={"detail": str(exc)})


app.include_router(tickets.router, prefix="/api")
app.include_router(misc.router, prefix="/api")
