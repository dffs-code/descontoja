"""
Scraper fallback — BeautifulSoup + requests.

Sites configurados via SCRAPER_SITES no .env.
Cada site pode ter regras CSS customizadas; caso contrário,
usa heurísticas genéricas.

Formato do SCRAPER_SITES:
    SCRAPER_SITES=https://site1.com,https://site2.com/ofertas
"""

import hashlib
import re
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from app.collectors.base import BaseCollector
from app.schemas.schemas import OfferData
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9",
    "Accept": "text/html,application/xhtml+xml,*/*",
}

# ── Regras por site ────────────────────────────────────────────────────────────
# Adicione regras específicas para novos sites sem mudar a lógica principal.

SITE_RULES: Dict[str, Dict] = {
    "promobit.com.br": {
        "offer_selector": "article.offer-card, div.offer-item",
        "title_selector": "h2, h3, .offer-title",
        "price_selector": ".offer-price, .price",
        "original_price_selector": ".original-price, .price-from",
        "image_selector": "img",
        "link_selector": "a",
        "category_selector": ".category",
    },
    "pelando.com.br": {
        "offer_selector": "article, .thread",
        "title_selector": "h2, h3, .thread-title",
        "price_selector": ".price, .offer-price",
        "original_price_selector": ".price-old",
        "image_selector": "img.thread-image",
        "link_selector": "a.thread-link",
        "category_selector": ".label",
    },
    # default: heurísticas genéricas (ver _generic_rules)
}


def _domain(url: str) -> str:
    return urlparse(url).netloc.replace("www.", "")


def _parse_br_price(text: str) -> Optional[float]:
    if not text:
        return None
    text = re.sub(r"[^\d,.]", "", text)
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        val = float(text)
        return val if val > 0 else None
    except ValueError:
        return None


def _url_hash(url: str, title: str) -> str:
    raw = f"{url}:{title}"
    return hashlib.md5(raw.encode()).hexdigest()[:16]


class ScraperCollector(BaseCollector):
    name = "scraper"

    def __init__(
        self,
        site_urls: Optional[List[str]] = None,
        delay_between_requests: float = 2.0,
        max_offers_per_site: int = 15,
    ):
        self.site_urls = site_urls or settings.scraper_sites_list
        self.delay = delay_between_requests
        self.max_offers = max_offers_per_site

    def _fetch(self) -> List[OfferData]:
        if not self.site_urls:
            logger.info("scraper_no_sites", msg="Nenhum site configurado em SCRAPER_SITES")
            return []

        offers: List[OfferData] = []
        for url in self.site_urls:
            try:
                items = self._scrape_site(url)
                offers.extend(items)
                logger.debug("scraper_site_done", url=url, found=len(items))
                time.sleep(self.delay)
            except Exception as e:
                logger.warning("scraper_site_error", url=url, error=str(e))

        return offers

    def _scrape_site(self, url: str) -> List[OfferData]:
        resp = requests.get(url, headers=REQUEST_HEADERS, timeout=20)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "lxml")
        domain = _domain(url)
        rules = SITE_RULES.get(domain) or self._generic_rules(soup)

        offers: List[OfferData] = []
        containers = soup.select(rules.get("offer_selector", "article, .offer, .product"))

        if not containers:
            logger.debug("scraper_no_containers", domain=domain, url=url)
            containers = [soup]  # tenta a página inteira como fallback

        for container in containers[: self.max_offers]:
            offer = self._parse_container(container, url, rules)
            if offer:
                offers.append(offer)

        return offers

    def _generic_rules(self, soup: BeautifulSoup) -> Dict:
        """Heurísticas genéricas para sites sem regras definidas."""
        # Tenta identificar os seletores mais prováveis
        return {
            "offer_selector": (
                "article, .offer, .product, .deal, "
                ".item, [class*='offer'], [class*='product'], [class*='deal']"
            ),
            "title_selector": "h1, h2, h3, .title, .name, [class*='title']",
            "price_selector": (
                ".price, [class*='price'], [itemprop='price'], "
                "strong, b"
            ),
            "original_price_selector": (
                ".original-price, .price-old, .price-from, "
                "[class*='original'], [class*='old'], del, s, strike"
            ),
            "image_selector": "img",
            "link_selector": "a",
            "category_selector": ".category, .tag, [class*='category']",
        }

    def _parse_container(
        self,
        container: BeautifulSoup,
        page_url: str,
        rules: Dict,
    ) -> Optional[OfferData]:
        # Título
        title_el = container.select_one(rules.get("title_selector", "h2, h3"))
        title = title_el.get_text(strip=True) if title_el else ""
        if not title or len(title) < 5:
            return None

        # Preço
        price_el = container.select_one(rules.get("price_selector", ".price"))
        price_text = price_el.get_text(strip=True) if price_el else ""
        price = _parse_br_price(price_text)
        if not price:
            # última tentativa: procura padrão R$ no texto do container
            price = self._find_price_in_text(container.get_text())
        if not price:
            return None

        # Preço original
        orig_el = container.select_one(rules.get("original_price_selector", "del, s"))
        orig_text = orig_el.get_text(strip=True) if orig_el else ""
        original_price = _parse_br_price(orig_text)

        # Desconto
        discount = None
        if original_price and original_price > price:
            discount = round((1 - price / original_price) * 100, 1)

        # Link
        link_el = container.select_one(rules.get("link_selector", "a"))
        link = ""
        if link_el:
            href = link_el.get("href", "")
            link = urljoin(page_url, href) if href else page_url

        # Imagem
        img_el = container.select_one(rules.get("image_selector", "img"))
        image_url = None
        if img_el:
            image_url = (
                img_el.get("src")
                or img_el.get("data-src")
                or img_el.get("data-lazy-src")
            )
            if image_url and image_url.startswith("//"):
                image_url = "https:" + image_url

        # Categoria
        cat_el = container.select_one(rules.get("category_selector", ".category"))
        category = cat_el.get_text(strip=True).lower() if cat_el else None

        return OfferData(
            source="scraper",
            external_id=_url_hash(link or page_url, title),
            title=title,
            price=price,
            original_price=original_price,
            discount=discount,
            image_url=image_url,
            affiliate_url=link or page_url,
            category=category,
            collected_at=datetime.now(timezone.utc),
        )

    def _find_price_in_text(self, text: str) -> Optional[float]:
        """Extrai o primeiro R$ encontrado no texto livre."""
        match = re.search(r"R\$\s*([\d\.]+,\d{2})", text)
        if match:
            return _parse_br_price(match.group(1))
        match = re.search(r"R\$\s*(\d+)", text)
        if match:
            return _parse_br_price(match.group(1))
        return None