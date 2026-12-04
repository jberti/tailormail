from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.logging_setup import configure_logging


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.db import session_scope
    from app.services.auth import bootstrap_admin

    with session_scope() as db:
        bootstrap_admin(db)
    yield


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(title="TailorMail", version="0.1.0", lifespan=lifespan)
    settings = get_settings()
    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        return JSONResponse(
            {"error": {"code": exc.status_code, "message": str(exc.detail)}},
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        fields = {".".join(str(p) for p in e["loc"][1:]) or str(e["loc"][0]): e["msg"] for e in exc.errors()}
        return JSONResponse(
            {"error": {"code": 422, "message": "Validation error", "fields": fields}}, status_code=422
        )

    @app.get("/healthz", tags=["public"])
    def healthz() -> dict:
        return {"status": "ok"}

    from app.api import register_routers

    register_routers(app)
    return app


app = create_app()
