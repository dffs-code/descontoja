"""
API Routes — Endpoints FastAPI para produtos e posts.

Endpoints:
  GET /products/{id} — Detalhes de produto
  GET /posts/{id} — Detalhes de post
  GET /channels/{id} — Detalhes de channel
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.schemas import (
    ChannelResponse,
    PostResponse,
    ProductResponse,
)
from app.db.models import Channel, Post, Product
from app.db.session import get_db

router = APIRouter()


# ── Products ───────────────────────────────────────────────────────────────────

@router.get(
    "/products/{product_id}",
    response_model=ProductResponse,
    summary="Detalhes do Produto",
    description="Retorna detalhes de um produto específico.",
)
async def get_product(
    product_id: int,
    db: Session = Depends(get_db),
):
    """Detalhes de um produto."""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Produto não encontrado")

    return product


# ── Posts ──────────────────────────────────────────────────────────────────────

@router.get(
    "/posts/{post_id}",
    response_model=PostResponse,
    summary="Detalhes do Post",
    description="Retorna detalhes de uma publicação específica.",
)
async def get_post(
    post_id: int,
    db: Session = Depends(get_db),
):
    """Detalhes de um post."""
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post não encontrado")

    return post


# ── Channels ───────────────────────────────────────────────────────────────────

@router.get(
    "/channels/{channel_id}",
    response_model=ChannelResponse,
    summary="Detalhes do Canal",
    description="Retorna detalhes de um canal específico.",
)
async def get_channel(
    channel_id: int,
    db: Session = Depends(get_db),
):
    """Detalhes de um channel."""
    channel = db.query(Channel).filter(Channel.id == channel_id).first()
    if not channel:
        raise HTTPException(status_code=404, detail="Canal não encontrado")

    return channel
