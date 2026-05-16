"""
API Routes — Endpoint principal de health check.

Endpoint:
  GET /health — Status da aplicação
"""

from datetime import datetime, timezone

from fastapi import APIRouter

from app.api.schemas import HealthResponse

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health Check",
    description="Verifica se a aplicação está saudável e funcionando.",
)
async def health_check():
    """Health check simples."""
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
