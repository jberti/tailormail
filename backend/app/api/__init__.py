from fastapi import APIRouter, FastAPI

API_PREFIX = "/api/v1"


def register_routers(app: FastAPI) -> None:
    from app.api import (
        agent_credentials,
        app_settings,
        audit,
        auth,
        campaigns,
        devices,
        public,
        recipients,
        runs,
        segments,
        templates,
        users,
    )

    api = APIRouter(prefix=API_PREFIX)
    for module in (
        auth,
        users,
        audit,
        recipients,
        runs,
        segments,
        templates,
        campaigns,
        agent_credentials,
        app_settings,
        devices,
    ):
        api.include_router(module.router)
    app.include_router(api)
    app.include_router(public.router)
