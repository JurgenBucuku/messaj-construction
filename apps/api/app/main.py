"""FastAPI application factory. OpenAPI docs: /docs (Swagger) and /redoc."""

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.audit import RequestContextMiddleware
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.modules.admin.router import router as admin_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.mfa import router as mfa_router
from app.modules.auth.router import router as auth_router
from app.modules.catalog.authoring import router as authoring_router
from app.modules.catalog.router import router as catalog_router
from app.modules.clearing.router import router as clearing_router
from app.modules.collections.router import router as collections_router
from app.modules.crm.router import router as crm_router
from app.modules.design.assets import router as assets_router
from app.modules.design.configuration import router as architecture_configuration_router
from app.modules.design.floor_album import router as floor_album_router
from app.modules.design.lifecycle import router as lifecycle_router
from app.modules.design.router import router as design_router
from app.modules.design.studio import router as studio_router
from app.modules.documents.router import router as documents_router
from app.modules.integrations.alpha.router import router as alpha_router
from app.modules.inventory.router import router as reservations_router
from app.modules.notes.router import router as notes_router
from app.modules.onboarding.router import router as onboarding_router
from app.modules.portal.router import router as portal_router
from app.modules.public.router import router as public_router
from app.modules.reporting.center import router as reports_center_router
from app.modules.reporting.router import router as reporting_router
from app.modules.requests.router import router as requests_router
from app.modules.sales.router import router as sales_router


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title=s.app_name,
        version="0.8.0",
        description="Messaj Construction Management API (sq/en). "
        "Send `Accept-Language: sq|en` for localized messages.",
        openapi_url=f"{s.api_prefix}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "ok", "env": s.app_env}

    api = APIRouter(prefix=s.api_prefix)
    for r in (
        auth_router,
        mfa_router,
        catalog_router,
        authoring_router,
        reservations_router,
        crm_router,
        sales_router,
        collections_router,
        design_router,
        assets_router,
        architecture_configuration_router,
        floor_album_router,
        lifecycle_router,
        studio_router,
        reporting_router,
        reports_center_router,
        clearing_router,
        documents_router,
        notes_router,
        alpha_router,
        public_router,
        requests_router,
        portal_router,
        admin_router,
        audit_router,
        onboarding_router,
    ):
        api.include_router(r)
    app.include_router(api)
    return app


app = create_app()
