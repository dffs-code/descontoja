"""
Amazon Product Advertising API v5 collector.

Documentação: https://webservices.amazon.com/paapi5/documentation/

Requer:
    AMAZON_ACCESS_KEY
    AMAZON_SECRET_KEY
    AMAZON_ASSOCIATE_TAG
    AMAZON_COUNTRY=BR

Instala: amazon-paapi5 (já em requirements.txt)
"""

import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from app.collectors.base import BaseCollector
from app.schemas.schemas import OfferData
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Categorias que valem a pena buscar na Amazon BR
DEFAULT_SEARCH_KEYWORDS = [
    "smartphone ofertas",
    "notebook promoção",
    "fone bluetooth",
    "smart tv",
    "airfryer",
    "kindle",
    "processador",
    "placa de video",
    "headset gamer",
    "monitor",
]

AMAZON_HOSTS = {
    "BR": "webservices.amazon.com.br",
    "US": "webservices.amazon.com",
    "UK": "webservices.amazon.co.uk",
}

AMAZON_REGIONS = {
    "BR": "us-east-1",  # BR usa us-east-1
    "US": "us-east-1",
    "UK": "eu-west-1",
}

AMAZON_MARKETPLACES = {
    "BR": "www.amazon.com.br",
    "US": "www.amazon.com",
    "UK": "www.amazon.co.uk",
}


class AmazonCollector(BaseCollector):
    name = "amazon"

    def __init__(
        self,
        keywords: Optional[List[str]] = None,
        max_results_per_keyword: int = 3,
    ):
        self.access_key = settings.amazon_access_key
        self.secret_key = settings.amazon_secret_key
        self.associate_tag = settings.amazon_associate_tag
        self.country = settings.amazon_country.upper()
        self.keywords = keywords or DEFAULT_SEARCH_KEYWORDS
        self.max_results = max_results_per_keyword

        self.host = AMAZON_HOSTS.get(self.country, AMAZON_HOSTS["BR"])
        self.region = AMAZON_REGIONS.get(self.country, "us-east-1")
        self.marketplace = AMAZON_MARKETPLACES.get(self.country, AMAZON_MARKETPLACES["BR"])

    def _is_configured(self) -> bool:
        return bool(self.access_key and self.secret_key and self.associate_tag)

    def _fetch(self) -> List[OfferData]:
        if not self._is_configured():
            logger.warning(
                "amazon_not_configured",
                msg="Configure AMAZON_ACCESS_KEY, AMAZON_SECRET_KEY e AMAZON_ASSOCIATE_TAG",
            )
            return []

        offers: List[OfferData] = []
        for keyword in self.keywords:
            try:
                results = self._search_items(keyword)
                offers.extend(results)
                logger.debug("amazon_keyword_done", keyword=keyword, found=len(results))
            except Exception as e:
                logger.warning("amazon_keyword_error", keyword=keyword, error=str(e))

        return offers

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    def _search_items(self, keyword: str) -> List[OfferData]:
        payload = {
            "Keywords": keyword,
            "Marketplace": self.marketplace,
            "PartnerTag": self.associate_tag,
            "PartnerType": "Associates",
            "Resources": [
                "Images.Primary.Large",
                "ItemInfo.Title",
                "ItemInfo.Features",
                "Offers.Listings.Price",
                "Offers.Listings.SavingBasis",
                "Offers.Listings.Promotions",
                "Offers.Listings.Availability.Type",
                "Offers.Summaries.HighestPrice",
                "Offers.Summaries.LowestPrice",
                "BrowseNodeInfo.BrowseNodes",
                "CustomerReviews.StarRating",
                "CustomerReviews.Count",
            ],
            "SearchIndex": "All",
            "ItemCount": self.max_results,
            "SortBy": "Relevance",
        }

        response = self._signed_request(
            operation="SearchItems",
            payload=payload,
        )

        return self._parse_search_response(response)

    def _parse_search_response(self, response: Dict[str, Any]) -> List[OfferData]:
        offers: List[OfferData] = []

        items = (
            response
            .get("SearchResult", {})
            .get("Items", [])
        )

        for item in items:
            try:
                offer = self._parse_item(item)
                if offer:
                    offers.append(offer)
            except Exception as e:
                asin = item.get("ASIN", "?")
                logger.warning("amazon_parse_item_error", asin=asin, error=str(e))

        return offers

    def _parse_item(self, item: Dict[str, Any]) -> Optional[OfferData]:
        asin = item.get("ASIN")
        if not asin:
            return None

        # Título
        title = (
            item.get("ItemInfo", {})
            .get("Title", {})
            .get("DisplayValue", "")
        )
        if not title:
            return None

        # Preço atual
        listings = (
            item.get("Offers", {})
            .get("Listings", [])
        )
        if not listings:
            return None

        listing = listings[0]
        price_data = listing.get("Price", {})
        price = price_data.get("Amount")
        if not price:
            return None

        # Preço original (SavingBasis)
        saving_basis = listing.get("SavingBasis", {})
        original_price = saving_basis.get("Amount")

        # Desconto %
        discount_pct = None
        if original_price and original_price > price:
            discount_pct = round((1 - price / original_price) * 100, 1)

        # Imagem
        image_url = (
            item.get("Images", {})
            .get("Primary", {})
            .get("Large", {})
            .get("URL")
        )

        # Categoria
        nodes = (
            item.get("BrowseNodeInfo", {})
            .get("BrowseNodes", [])
        )
        category = nodes[0].get("DisplayName") if nodes else None

        # Rating
        reviews = item.get("CustomerReviews", {})
        rating = reviews.get("StarRating", {}).get("Value")

        # Disponibilidade
        availability = listing.get("Availability", {}).get("Type")

        # URL afiliada
        affiliate_url = (
            f"https://{self.marketplace}/dp/{asin}"
            f"?tag={self.associate_tag}"
        )

        return OfferData(
            source="amazon",
            external_id=asin,
            title=title,
            price=float(price),
            original_price=float(original_price) if original_price else None,
            discount=discount_pct,
            image_url=image_url,
            affiliate_url=affiliate_url,
            category=self._normalize_category(category),
            rating=float(rating) if rating else None,
            availability=availability,
            collected_at=datetime.now(timezone.utc),
        )

    def _normalize_category(self, raw: Optional[str]) -> Optional[str]:
        """Mapeia categorias Amazon para categorias internas."""
        if not raw:
            return None
        mapping = {
            "Eletrônicos": "eletronicos",
            "Electronics": "eletronicos",
            "Computers": "informatica",
            "Informática": "informatica",
            "Cell Phones": "smartphones",
            "Celulares": "smartphones",
            "Video Games": "games",
            "Games": "games",
            "Home": "casa",
            "Casa": "casa",
            "Fashion": "moda",
            "Moda": "moda",
        }
        for key, value in mapping.items():
            if key.lower() in raw.lower():
                return value
        return raw.lower().replace(" ", "_")

    # ── AWS Signature V4 ──────────────────────────────────────────────────────

    def _signed_request(self, operation: str, payload: Dict) -> Dict:
        """Assina e executa requisição para a PA-API v5."""
        import hashlib
        import hmac
        from datetime import datetime, timezone

        endpoint = f"https://{self.host}/paapi5/{operation.lower()}"
        body = json.dumps(payload, ensure_ascii=False)
        body_bytes = body.encode("utf-8")

        now = datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")

        canonical_uri = f"/paapi5/{operation.lower()}"
        canonical_querystring = ""
        canonical_headers = (
            f"content-encoding:amz-1.0\n"
            f"content-type:application/json; charset=utf-8\n"
            f"host:{self.host}\n"
            f"x-amz-date:{amz_date}\n"
            f"x-amz-target:com.amazon.paapi5.v1.ProductAdvertisingAPIv1.{operation}\n"
        )
        signed_headers = "content-encoding;content-type;host;x-amz-date;x-amz-target"

        payload_hash = hashlib.sha256(body_bytes).hexdigest()
        canonical_request = "\n".join([
            "POST",
            canonical_uri,
            canonical_querystring,
            canonical_headers,
            signed_headers,
            payload_hash,
        ])

        credential_scope = f"{date_stamp}/{self.region}/ProductAdvertisingAPI/aws4_request"
        string_to_sign = "\n".join([
            "AWS4-HMAC-SHA256",
            amz_date,
            credential_scope,
            hashlib.sha256(canonical_request.encode()).hexdigest(),
        ])

        def _sign(key: bytes, msg: str) -> bytes:
            return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

        signing_key = _sign(
            _sign(
                _sign(
                    _sign(
                        f"AWS4{self.secret_key}".encode("utf-8"),
                        date_stamp,
                    ),
                    self.region,
                ),
                "ProductAdvertisingAPI",
            ),
            "aws4_request",
        )

        signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

        auth_header = (
            f"AWS4-HMAC-SHA256 "
            f"Credential={self.access_key}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, "
            f"Signature={signature}"
        )

        headers = {
            "content-encoding": "amz-1.0",
            "content-type": "application/json; charset=utf-8",
            "host": self.host,
            "x-amz-date": amz_date,
            "x-amz-target": f"com.amazon.paapi5.v1.ProductAdvertisingAPIv1.{operation}",
            "Authorization": auth_header,
        }

        resp = requests.post(endpoint, data=body_bytes, headers=headers, timeout=15)
        resp.raise_for_status()
        return resp.json()