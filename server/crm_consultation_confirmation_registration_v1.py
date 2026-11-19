"""Register consultation confirmation directly on the existing CRM router.

Avoid nested APIRouter.include_router: some installed FastAPI versions defer
nested router expansion with an _IncludedRouter placeholder.
No network or database access occurs at registration time.
"""
from fastapi.routing import APIRoute

from crm_consultation_confirmation_api_v1 import (
    create_confirmation_router,
    local_google_calendar_service,
)


def register_confirmation_routes(crm_router, *, admin_auth, db_connect):
    child = create_confirmation_router(
        admin_auth=admin_auth,
        db_connect=db_connect,
        google_service_factory=local_google_calendar_service,
        prefix="",
    )

    for route in child.routes:
        if not isinstance(route, APIRoute):
            raise RuntimeError("unexpected_calendar_route_type")
        if route.path != "/consultations/{booking_id}/confirm" or route.methods != {"POST"}:
            raise RuntimeError("unexpected_calendar_route")
        expected = f"{crm_router.prefix}{route.path}"
        if any(getattr(existing, "path", None) == expected for existing in crm_router.routes):
            raise RuntimeError("calendar_route_already_registered")

        # Rebuild as a direct APIRoute, preserving endpoint signature and
        # its Depends(admin_auth) security check without nested-router behavior.
        crm_router.add_api_route(
            route.path,
            route.endpoint,
            methods=["POST"],
            name=route.name,
            tags=route.tags,
            include_in_schema=route.include_in_schema,
        )
    return crm_router
