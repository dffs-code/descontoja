"""
API Routes — Combina todos os routers em um único router principal.

Lazy loading para evitar circular dependencies.
"""

from fastapi import APIRouter

_api_router = None


def get_api_router():
    """Lazy load all routers and return the main router."""
    global _api_router
    if _api_router is None:
        from .actions import router as actions_router
        from .details import router as details_router
        from .health import router as health_router
        from .lists import router as lists_router
        
        _api_router = APIRouter(prefix="/api/v1")
        
        _api_router.include_router(health_router, tags=["Health"])
        _api_router.include_router(lists_router, tags=["Lists"])
        _api_router.include_router(details_router, tags=["Details"])
        _api_router.include_router(actions_router, tags=["Actions"])
    
    return _api_router


# For main.py: api_router = get_api_router()
api_router = property(fget=lambda self: get_api_router())