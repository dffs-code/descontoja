"""
OfferData — schema interno de oferta normalizada.

Todos os collectors retornam lista[OfferData].
O pipeline converte para Product (model do banco).
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class OfferData:
    # Identificação
    source: str                     # "amazon" | "rss" | "scraper"
    external_id: str                # id único na fonte

    # Produto
    title: str
    price: float
    affiliate_url: str

    # Opcionais
    original_price: Optional[float] = None
    discount: Optional[float] = None        # 0–100
    image_url: Optional[str] = None
    category: Optional[str] = None
    rating: Optional[float] = None          # 0–5
    availability: Optional[str] = None
    description: Optional[str] = None

    collected_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    # ── helpers ──────────────────────────────────────────────────────────────

    @property
    def discount_percent(self) -> Optional[float]:
        if self.discount is not None:
            return self.discount
        if self.original_price and self.original_price > 0:
            return round((1 - self.price / self.original_price) * 100, 1)
        return None

    @property
    def savings(self) -> Optional[float]:
        """Valor economizado em reais."""
        if self.original_price and self.price:
            return round(self.original_price - self.price, 2)
        return None

    def is_valid(self) -> bool:
        """Descarta ofertas sem preço ou sem URL."""
        return bool(
            self.title
            and self.price > 0
            and self.affiliate_url
        )

    def __repr__(self) -> str:
        pct = self.discount_percent
        disc = f" -{pct:.0f}%" if pct else ""
        return f"<OfferData [{self.source}] R${self.price:.2f}{disc} {self.title[:40]!r}>"