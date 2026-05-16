"""
RSS / Atom feed collector.

Ingestor genérico: qualquer feed que tenha preço + link funciona.
Feeds configurados via RSS_FEEDS no .env (separados por vírgula).

Feeds populares de achadinhos BR:
  https://www.promobit.com.br/feed/
  https://www.pelando.com.br/rss
  https://www.melhoresdescontos.com.br/feed/
"""

import hashlib
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional
from urllib.parse import urlparse

import feedparser
import requests

from app.collectors.base import BaseCollector
from app.schemas.schemas import OfferData
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Padrões para extração de preço do texto
PRICE_PATTERNS = [
    r"R\$\s*([\d\.]+,\d{2})",       # R$ 1.299,90
    r"R\$\s*([\d]+)",                # R$ 1299
    r"por\s+R\$\s*([\d\.]+,\d{2})", # por R$ 1.299,90
    r"([\d\.]+,\d{2})\s*reais",     # 1.299,90 reais
]

ORIGINAL_PRICE_PATTERNS = [
    r"de\s+R\$\s*([\d\.]+,\d{2})",  # de R$ 1.999,90
    r"era\s+R\$\s*([\d\.]+,\d{2})", # era R$ 1.999,90
    r"antes\s+R\$\s*([\d\.]+,\d{2})",
]

DISCOUNT_PATTERNS = [
    r"(\d{1,3})%\s*(?:off|de desconto|OFF)",
    r"desconto\s+de\s+(\d{1,3})%",
]

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; AchadinhosBot/1.0; "
        "+https://github.com/seu-user/achadinhos)"
    ),
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
}


def _parse_br_price(text: str) -> Optional[float]:
    """Converte 'R$ 1.299,90' → 1299.90."""
    if not text:
        return None
    cleaned = text.replace(".", "").replace(",", ".")
    cleaned = re.sub(r"[^\d.]", "", cleaned)
    try:
        return float(cleaned)
    except ValueError:
        return None


def _extract_price(text: str, patterns: List[str]) -> Optional[float]:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return _parse_br_price(match.group(1))
    return None


def _extract_discount(text: str) -> Optional[float]:
    for pattern in DISCOUNT_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                val = float(match.group(1))
                if 1 <= val <= 99:
                    return val
            except ValueError:
                pass
    return None


def _entry_id(feed_url: str, entry) -> str:
    """ID estável para um entry do feed."""
    raw = getattr(entry, "id", None) or getattr(entry, "link", None) or entry.get("title", "")
    return hashlib.md5(f"{feed_url}:{raw}".encode()).hexdigest()[:16]


def _entry_text(entry) -> str:
    """Junta título + summary + content para extração de preços."""
    parts = [
        getattr(entry, "title", "") or "",
        getattr(entry, "summary", "") or "",
    ]
    content = getattr(entry, "content", [])
    if content:
        parts.append(content[0].get("value", "") or "")
    return " ".join(parts)


def _extract_image(entry) -> Optional[str]:
    """Tenta extrair imagem do entry."""
    # media:content ou media:thumbnail
    media = getattr(entry, "media_content", [])
    if media:
        return media[0].get("url")

    media_thumb = getattr(entry, "media_thumbnail", [])
    if media_thumb:
        return media_thumb[0].get("url")

    # enclosure (imagem anexada)
    enclosures = getattr(entry, "enclosures", [])
    for enc in enclosures:
        if enc.get("type", "").startswith("image/"):
            return enc.get("href")

    # img tag no summary
    summary = getattr(entry, "summary", "") or ""
    img_match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', summary)
    if img_match:
        return img_match.group(1)

    return None


def _entry_published(entry) -> datetime:
    import time
    pub = getattr(entry, "published_parsed", None)
    if pub:
        try:
            return datetime.fromtimestamp(time.mktime(pub), tz=timezone.utc)
        except Exception:
            pass
    return datetime.now(timezone.utc)


class RSSCollector(BaseCollector):
    name = "rss"

    def __init__(self, feed_urls: Optional[List[str]] = None):
        self.feed_urls = feed_urls or settings.rss_feeds_list

    def _fetch(self) -> List[OfferData]:
        if not self.feed_urls:
            logger.warning(
                "rss_no_feeds",
                msg="Nenhum feed configurado. Adicione RSS_FEEDS no .env",
            )
            return []

        offers: List[OfferData] = []
        for url in self.feed_urls:
            try:
                items = self._parse_feed(url)
                offers.extend(items)
                logger.debug("rss_feed_done", url=url, found=len(items))
            except Exception as e:
                logger.warning("rss_feed_error", url=url, error=str(e))

        return offers

    def _parse_feed(self, feed_url: str) -> List[OfferData]:
        # feedparser aceita URL diretamente; passa headers custom via requests
        try:
            resp = requests.get(feed_url, headers=REQUEST_HEADERS, timeout=20)
            resp.raise_for_status()
            feed = feedparser.parse(resp.content)
        except Exception:
            # fallback: feedparser busca direto
            feed = feedparser.parse(feed_url)

        if feed.bozo and not feed.entries:
            logger.warning("rss_feed_bozo", url=feed_url, exc=str(feed.bozo_exception))
            return []

        offers: List[OfferData] = []
        for entry in feed.entries:
            offer = self._parse_entry(feed_url, entry)
            if offer:
                offers.append(offer)

        return offers

    def _parse_entry(self, feed_url: str, entry) -> Optional[OfferData]:
        title = (getattr(entry, "title", "") or "").strip()
        link = getattr(entry, "link", "") or ""

        if not title or not link:
            return None

        full_text = _entry_text(entry)

        # Extrai preço atual
        price = _extract_price(full_text, PRICE_PATTERNS)
        if not price:
            return None  # sem preço → descarta

        original_price = _extract_price(full_text, ORIGINAL_PRICE_PATTERNS)
        discount = _extract_discount(full_text)

        # Calcula desconto se não vier explícito
        if not discount and original_price and original_price > price:
            discount = round((1 - price / original_price) * 100, 1)

        return OfferData(
            source="rss",
            external_id=_entry_id(feed_url, entry),
            title=title,
            price=price,
            original_price=original_price,
            discount=discount,
            image_url=_extract_image(entry),
            affiliate_url=link,
            category=self._guess_category(title + " " + full_text),
            collected_at=_entry_published(entry),
        )

    def _guess_category(self, text: str) -> Optional[str]:
        """Heurística simples de categoria por palavras-chave."""
        text_lower = text.lower()
        rules = [
            ("smartphones", ["smartphone", "iphone", "samsung galaxy", "celular"]),
            ("informatica", ["notebook", "laptop", "computador", "ssd", "memória ram", "placa"]),
            ("eletronicos", ["tv", "televisão", "monitor", "áudio", "fone", "headset", "câmera"]),
            ("games", ["playstation", "xbox", "nintendo", "jogo", "game", "controle"]),
            ("casa", ["airfryer", "geladeira", "fogão", "microondas", "aspirador", "cafeteira"]),
            ("moda", ["tênis", "roupa", "calçado", "camiseta", "jaqueta"]),
        ]
        for category, keywords in rules:
            if any(kw in text_lower for kw in keywords):
                return category
        return None