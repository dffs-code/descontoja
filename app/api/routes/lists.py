"""
API Routes — Endpoints para listar recursos (paginado).

Endpoints:
  GET /products — Lista produtos
  GET /posts — Lista posts
  GET /channels — Lista canais
"""

from fastapi import APIRouter, Depends, Query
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
    "/products",
    response_model=list[ProductResponse],
    summary="Listar Produtos",
    description="Retorna lista paginada de produtos.",
)
async def list_products(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Lista produtos com paginação."""
    products = db.query(Product).offset(skip).limit(limit).all()
    return products


# ── Posts ───────────────────────────────────────────────────────────────────

@router.get(
    "/posts",
    response_model=list[PostResponse],
    summary="Listar Posts",
    description="Retorna lista paginada de posts publicados.",
)
async def list_posts(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Lista posts com paginação."""
    posts = db.query(Post).offset(skip).limit(limit).all()
    return posts


# ── Channels ───────────────────────────────────────────────────────────────────

@router.get(
    "/channels",
    response_model=list[ChannelResponse],
    summary="Listar Canais",
    description="Retorna lista de canais de publicação.",
)
async def list_channels(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Lista canais com paginação."""
    channels = db.query(Channel).offset(skip).limit(limit).all()
    return channels
