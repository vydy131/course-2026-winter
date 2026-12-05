import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import add_error_handlers
from app.core.config import get_settings
from app.modules.auth.router import router as auth_router
from app.modules.ballots.router import router as ballots_router
from app.modules.elections.router import router as elections_router
from app.modules.public.router import router as public_router
from app.modules.users.router import router as users_router

settings = get_settings()
app = FastAPI(
    title="Transparent Vote API",
    version="0.1.0",
    docs_url="/docs" if settings.app_debug else None,
    redoc_url=None,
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
    return {"status": "ok"}
