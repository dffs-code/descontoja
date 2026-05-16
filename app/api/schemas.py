"""
API Schemas — Pydantic models para requests/responses.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ── Health ─────────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    """Response do health check."""

    status: str = Field(..., example="healthy")
    timestamp: str = Field(..., example="2026-05-13T19:00:00Z")
    version: str = Field(default="1.0.0")


# ── Products ───────────────────────────────────────────────────────────────────

class ProductResponse(BaseModel):
    """Produto em response."""

    id: int
    source: str
    external_id: str
    title: str
    price: float
    original_price: Optional[float]
    discount: Optional[float]
    image_url: Optional[str]
    affiliate_url: str
    category: Optional[str]
    rating: Optional[float]
    score: Optional[float]
    created_at: datetime

    class Config:
        from_attributes = True


class ProductListResponse(BaseModel):
    """Lista de produtos."""

    total: int
    items: list[ProductResponse]


# ── Posts ──────────────────────────────────────────────────────────────────────

class PostResponse(BaseModel):
    """Post (publicação) em response."""

    id: int
    product_id: int
    channel: str
    status: str
    message_id: Optional[int]
    published_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


class PostListResponse(BaseModel):
    """Lista de posts."""

    total: int
    items: list[PostResponse]


# ── Channels ───────────────────────────────────────────────────────────────────

class ChannelCreate(BaseModel):
    """Request para criar channel."""

    name: str = Field(..., min_length=1, max_length=100)
    channel_type: str = Field(default="telegram", example="telegram")
    telegram_chat_id: Optional[str] = None
    active: bool = True
    cooldown_minutes: int = 60


class ChannelResponse(BaseModel):
    """Channel em response."""

    id: int
    name: str
    channel_type: str
    telegram_chat_id: Optional[str]
    active: bool
    cooldown_minutes: int
    created_at: datetime

    class Config:
        from_attributes = True


class ChannelListResponse(BaseModel):
    """Lista de channels."""

    total: int
    items: list[ChannelResponse]


# ── Pipeline ───────────────────────────────────────────────────────────────────

class PipelineRunRequest(BaseModel):
    """Request para rodar pipeline."""

    use_db: bool = Field(default=False, description="Persistir em banco de dados")


class PipelineRunResponse(BaseModel):
    """Response da execução do pipeline."""

    status: str
    total_offers_collected: Optional[int] = None
    total_offers_ranked: Optional[int] = None
    publishing: Optional[dict] = None
    duration_seconds: float
    error: Optional[str] = None


# ── Errors ─────────────────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    """Response padrão de erro."""

    detail: str
    status_code: int
    timestamp: str
