import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text

from app.api.errors import DomainError, add_error_handlers
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import Election, ElectionStatus
from app.modules.auth.router import router as auth_router
from app.modules.ballots.router import router as ballots_router
from app.modules.elections.router import router as elections_router
from app.modules.elections.router import synchronize
from app.modules.public.router import router as public_router
from app.modules.users.router import router as users_router
from app.modules.verification.crypto import KeyProvider


def run_lifecycle() -> None:
    with SessionLocal() as db:
        elections = db.scalars(
            select(Election).where(
                Election.status.in_([ElectionStatus.SCHEDULED, ElectionStatus.ACTIVE])
            )
        ).all()
        for election in elections:
            synchronize(db, election)


async def lifecycle_loop() -> None:
    while True:
        await asyncio.sleep(15)
        await asyncio.to_thread(run_lifecycle)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(lifecycle_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


settings = get_settings()
app = FastAPI(
    title="Transparent Vote API",
    version="0.1.0",
    docs_url="/docs" if settings.app_debug else None,
    redoc_url=None,
    lifespan=lifespan,
)
add_error_handlers(app)
app.include_router(auth_router)
app.include_router(elections_router)
app.include_router(ballots_router)
app.include_router(public_router)
app.include_router(users_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
    request.state.request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


@app.get("/health/live", tags=["health"])
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def ready() -> dict[str, str]:
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        KeyProvider().public_bytes()
    except Exception:
        raise DomainError(503, "NOT_READY", "База данных или ключ недоступны") from None
    return {"status": "ok"}
