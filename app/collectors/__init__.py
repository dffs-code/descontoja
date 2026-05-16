"""
Collectors — ponto de entrada unificado.

Uso simples:
    from app.collectors import collect_all
    offers = collect_all()
"""

from typing import List

from app.collectors.amazon import AmazonCollector
from app.collectors.base import BaseCollector
from app.collectors.rss import RSSCollector
from app.collectors.scraper import ScraperCollector
from app.schemas.schemas import OfferData
from app.core.logging import get_logger

logger = get_logger(__name__)


def collect_all() -> List[OfferData]:
    """
    Executa todos os collectors na ordem:
      1. Amazon PA-API
      2. RSS feeds
      3. Scraper fallback

    Retorna lista consolidada de OfferData válidas (sem duplicatas por URL).
    """
    collectors: List[BaseCollector] = [
        AmazonCollector(),
        RSSCollector(),
        ScraperCollector(),
    ]

    seen_urls: set = set()
    all_offers: List[OfferData] = []

    for collector in collectors:
        offers = collector.collect()
        for offer in offers:
            if offer.affiliate_url not in seen_urls:
                seen_urls.add(offer.affiliate_url)
                all_offers.append(offer)

    logger.info("collect_all_done", total=len(all_offers))
    return all_offers


__all__ = [
    "collect_all",
    "AmazonCollector",
    "RSSCollector",
    "ScraperCollector",
    "BaseCollector",
    "OfferData",
]