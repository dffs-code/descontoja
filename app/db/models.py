"""
Modelos principais do Achadinhos Bot.

products  → ofertas coletadas e normalizadas
channels  → canais de publicação (Telegram, futuro WhatsApp)
posts     → registro de publicações (produto × canal)
"""

from datetime import datetime
from enum import Enum as PyEnum
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


# ─── Enums ────────────────────────────────────────────────────────────────────


class OfferSource(str, PyEnum):
    amazon = "amazon"
    rss = "rss"
    scraper = "scraper"
    manual = "manual"


class PostStatus(str, PyEnum):
    pending = "pending"
    published = "published"
    failed = "failed"
    skipped = "skipped"


class ChannelType(str, PyEnum):
    telegram = "telegram"
    whatsapp = "whatsapp"  # futuro


# ─── Models ───────────────────────────────────────────────────────────────────


class Product(Base, TimestampMixin):
    """Oferta normalizada de qualquer fonte."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Identificação
    source: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    # Dados do produto
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    original_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    discount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 0-100

    # Mídia e links
    image_url: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    affiliate_url: Mapped[str] = mapped_column(String(2000), nullable=False)

    # Classificação
    category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 0-5
    availability: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Score calculado pelo ranking engine
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True, index=True)

    # Controle
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    collected_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relacionamentos
    posts: Mapped[list["Post"]] = relationship("Post", back_populates="product")

    # Constraint: mesma fonte não repete o mesmo produto
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_product_source_external"),
    )

    def __repr__(self) -> str:
        return f"<Product id={self.id} source={self.source} title={self.title[:40]!r}>"

    @property
    def discount_percent(self) -> Optional[float]:
        """Calcula desconto % se não vier preenchido."""
        if self.discount is not None:
            return self.discount
        if self.original_price and self.original_price > 0 and self.price:
            return round((1 - self.price / self.original_price) * 100, 1)
        return None

    @property
    def savings(self) -> Optional[float]:
        """Valor economizado em reais."""
        if self.original_price and self.price:
            return round(self.original_price - self.price, 2)
        return None


class Channel(Base, TimestampMixin):
    """Canal de publicação (Telegram hoje, WhatsApp no futuro)."""

    __tablename__ = "channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    channel_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default=ChannelType.telegram
    )

    # Telegram
    telegram_chat_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Controle
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    cooldown_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)

    # Relacionamentos
    posts: Mapped[list["Post"]] = relationship("Post", back_populates="channel")

    def __repr__(self) -> str:
        return f"<Channel id={self.id} name={self.name!r} type={self.channel_type}>"


class Post(Base, TimestampMixin):
    """Registro de cada publicação de produto em um canal."""

    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Relacionamentos
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("channels.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Status
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default=PostStatus.pending, index=True
    )

    # Dados do Telegram
    message_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    copy_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Timestamps de publicação
    published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    failed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Retry
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relacionamentos
    product: Mapped["Product"] = relationship("Product", back_populates="posts")
    channel: Mapped["Channel"] = relationship("Channel", back_populates="posts")

    __table_args__ = (
        # Evita repost do mesmo produto no mesmo canal
        UniqueConstraint("product_id", "channel_id", name="uq_post_product_channel"),
    )

    def __repr__(self) -> str:
        return f"<Post id={self.id} product_id={self.product_id} status={self.status}>"
