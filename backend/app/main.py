import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import RequestLogMiddleware, configure_logging
from app.core.session import engine
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.conversations.router import router as conversations_router
from app.modules.departments.router import router as departments_router
from app.modules.tenants.router import router as tenant_router
from app.modules.users.router import router as users_router
from app.modules.webchat.router import router as webchat_router
from app.modules.whatsapp.router import router as whatsapp_router
from app.modules.whatsapp.router import webhook_router


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Plataforma SaaS de atendimento inteligente — API do MVP.",
    )
    app.add_middleware(RequestLogMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)

    for router in (
        auth_router,
        tenant_router,
        users_router,
        departments_router,
        audit_router,
        conversations_router,
        whatsapp_router,
        webchat_router,
        webhook_router,
    ):
        app.include_router(router, prefix="/api/v1")

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok"}

    logging.getLogger("nexora").info("app started", extra={"environment": settings.environment})
    return app


app = create_app()
