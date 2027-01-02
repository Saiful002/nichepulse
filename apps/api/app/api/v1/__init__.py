"""API v1 router package."""

from fastapi import APIRouter

from app.api.v1.endpoints.admin_billing import router as admin_billing_router
from app.api.v1.endpoints.admin_m03 import router as admin_m03_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.billing import router as billing_router
from app.api.v1.endpoints.business_config import router as business_config_router
from app.api.v1.endpoints.collection import router as collection_router
from app.api.v1.endpoints.competitors import router as competitors_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.industries_brands import router as industries_brands_router
from app.api.v1.endpoints.intelligence import router as intelligence_router
from app.api.v1.endpoints.internal_jobs import router as internal_jobs_router
from app.api.v1.endpoints.invitations import router as invitations_router
from app.api.v1.endpoints.members import router as members_router
from app.api.v1.endpoints.oauth import router as oauth_router
from app.api.v1.endpoints.organizations import router as organizations_router
from app.api.v1.endpoints.reports import router as reports_router
from app.api.v1.endpoints.sources_monitoring import router as sources_monitoring_router
from app.api.v1.endpoints.users import router as users_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["Health"])
api_router.include_router(auth_router)
api_router.include_router(oauth_router)
api_router.include_router(users_router)
api_router.include_router(organizations_router)
api_router.include_router(members_router)
api_router.include_router(invitations_router)
api_router.include_router(industries_brands_router)
api_router.include_router(business_config_router)
api_router.include_router(competitors_router)
api_router.include_router(collection_router)
api_router.include_router(intelligence_router)
api_router.include_router(reports_router)
api_router.include_router(billing_router)
api_router.include_router(sources_monitoring_router)
api_router.include_router(admin_m03_router)
api_router.include_router(admin_billing_router)
api_router.include_router(internal_jobs_router)
