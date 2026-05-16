"""
Offer Pipeline — Orquestração completa do fluxo de coleta até publicação.

Fluxo:
    1. Coleta ofertas de múltiplas fontes
    2. Normaliza e valida
    3. Persiste no banco
    4. Rankeia por score
    5. Gera copies
    6. Publica em Telegram
    7. Registra publicações

Pode rodar com ou sem banco de dados (MVP flexível).
"""

import asyncio
from datetime import datetime, timezone
from typing import List, Optional

from app.ai import get_copy_generator
from app.collectors import AmazonCollector, RSSCollector, ScraperCollector
from app.core.config import get_settings
from app.core.logging import get_logger
from app.publishers import get_telegram_publisher
from app.ranking import get_ranking_engine
from app.schemas.schemas import OfferData

logger = get_logger(__name__)
settings = get_settings()


class OfferPipeline:
    """Orquestrador do pipeline de ofertas."""

    def __init__(self, use_db: bool = False):
        self.use_db = use_db
        self.db_session = None

        # Inicializar componentes
        self.ranking_engine = get_ranking_engine()
        self.copy_generator = get_copy_generator()
        self.telegram = get_telegram_publisher()

    def _get_db(self):
        """Obtém sessão de BD se habilitado."""
        if not self.use_db:
            return None

        try:
            from app.db.session import get_db
            from contextlib import contextmanager

            @contextmanager
            def db_context():
                with get_db() as db:
                    yield db

            return db_context()
        except Exception as e:
            logger.warning("db_unavailable", error=str(e))
            return None

    # ── Coleta ─────────────────────────────────────────────────────────────────

    def _collect_offers(self) -> List[OfferData]:
        """
        Coleta ofertas de todas as fontes configuradas.

        Returns:
            Lista de OfferData
        """
        all_offers: List[OfferData] = []

        # Amazon
        try:
            if settings.amazon_access_key and settings.amazon_secret_key:
                amazon = AmazonCollector()
                offers = amazon.collect()
                all_offers.extend(offers)
                logger.info("collection_amazon_done", count=len(offers))
            else:
                logger.debug("collection_amazon_skipped", reason="not_configured")
        except Exception as e:
            logger.warning("collection_amazon_failed", error=str(e))

        # RSS
        try:
            if settings.rss_feeds_list:
                rss = RSSCollector(feed_urls=settings.rss_feeds_list)
                offers = rss.collect()
                all_offers.extend(offers)
                logger.info("collection_rss_done", count=len(offers))
            else:
                logger.debug("collection_rss_skipped", reason="not_configured")
        except Exception as e:
            logger.warning("collection_rss_failed", error=str(e))

        # Scraper
        try:
            if settings.scraper_sites_list:
                scraper = ScraperCollector(site_urls=settings.scraper_sites_list)
                offers = scraper.collect()
                all_offers.extend(offers)
                logger.info("collection_scraper_done", count=len(offers))
            else:
                logger.debug("collection_scraper_skipped", reason="not_configured")
        except Exception as e:
            logger.warning("collection_scraper_failed", error=str(e))

        logger.info("collection_complete", total_offers=len(all_offers))
        return all_offers

    # ── Persistência ───────────────────────────────────────────────────────────

    def _persist_offers(self, offers: List[OfferData]) -> dict:
        """
        Persiste ofertas no banco (se habilitado).

        Returns:
            Dict com estatísticas {created: int, updated: int, skipped: int}
        """
        if not self.use_db:
            logger.debug("persistence_skipped", reason="db_disabled")
            return {"created": 0, "updated": 0, "skipped": 0}

        try:
            from app.db.models import Product
            from app.db.session import get_db

            stats = {"created": 0, "updated": 0, "skipped": 0}

            with get_db() as db:
                for offer in offers:
                    try:
                        # Verificar se já existe
                        existing = (
                            db.query(Product)
                            .filter(
                                Product.source == offer.source,
                                Product.external_id == offer.external_id,
                            )
                            .first()
                        )

                        if existing:
                            # Atualizar
                            existing.title = offer.title
                            existing.price = offer.price
                            existing.original_price = offer.original_price
                            existing.discount = offer.discount
                            existing.image_url = offer.image_url
                            existing.category = offer.category
                            existing.rating = offer.rating
                            existing.collected_at = datetime.now(timezone.utc)
                            stats["updated"] += 1
                        else:
                            # Criar
                            product = Product(
                                source=offer.source,
                                external_id=offer.external_id,
                                title=offer.title,
                                price=offer.price,
                                original_price=offer.original_price,
                                discount=offer.discount,
                                image_url=offer.image_url,
                                affiliate_url=offer.affiliate_url,
                                category=offer.category,
                                rating=offer.rating,
                                collected_at=datetime.now(timezone.utc),
                            )
                            db.add(product)
                            stats["created"] += 1

                    except Exception as e:
                        logger.warning(
                            "offer_persistence_failed",
                            offer_id=offer.external_id,
                            error=str(e),
                        )
                        stats["skipped"] += 1

            logger.info("persistence_complete", **stats)
            return stats

        except Exception as e:
            logger.error("persistence_failed", error=str(e))
            return {"created": 0, "updated": 0, "skipped": 0}

    # ── Ranking ────────────────────────────────────────────────────────────────

    def _rank_offers(self, offers: List[OfferData], top_n: int = 5) -> List[OfferData]:
        """
        Rankeia e seleciona top ofertas.

        Returns:
            Lista das top N ofertas
        """
        if not offers:
            logger.warning("ranking_no_offers")
            return []

        top_offers = self.ranking_engine.select_top(offers, top_n=top_n)
        logger.info("ranking_complete", total=len(offers), top=len(top_offers))
        return top_offers

    # ── Copy & Publish ─────────────────────────────────────────────────────────

    async def _generate_and_publish(
        self, offers: List[OfferData]
    ) -> dict:
        """
        Gera copies e publica em Telegram.

        Returns:
            Dict com estatísticas {generated: int, published: int, failed: int}
        """
        stats = {"generated": 0, "published": 0, "failed": 0}

        for offer in offers:
            try:
                # Gerar copy
                copy = self.copy_generator.generate(offer)
                stats["generated"] += 1

                logger.debug(
                    "copy_generated",
                    offer_id=offer.external_id,
                    copy_len=len(copy),
                )

                # Publicar
                try:
                    message_id = await self.telegram.publish_offer(offer, copy)
                    if message_id:
                        stats["published"] += 1
                        logger.info(
                            "offer_published",
                            offer_id=offer.external_id,
                            message_id=message_id,
                        )
                    else:
                        stats["failed"] += 1
                except Exception as e:
                    logger.error(
                        "publish_failed",
                        offer_id=offer.external_id,
                        error=str(e),
                    )
                    stats["failed"] += 1

            except Exception as e:
                logger.error(
                    "copy_or_publish_error",
                    offer_id=offer.external_id,
                    error=str(e),
                )
                stats["failed"] += 1

        logger.info("publish_complete", **stats)
        return stats

    # ── Pipeline Completo ──────────────────────────────────────────────────────

    async def run(self, use_db: bool = False) -> dict:
        """
        Executa pipeline completo ponta a ponta.

        Returns:
            Dict com estatísticas de todas as etapas
        """
        self.use_db = use_db
        start_time = datetime.now(timezone.utc)

        try:
            logger.info("pipeline_start")

            # 1. Coleta
            offers = self._collect_offers()
            if not offers:
                logger.warning("pipeline_no_offers")
                return {
                    "status": "no_offers",
                    "total_offers": 0,
                    "duration_seconds": 0,
                }

            # 2. Persistência (opcional)
            persist_stats = self._persist_offers(offers)

            # 3. Ranking
            top_offers = self._rank_offers(offers, top_n=settings.max_offers_per_run)

            # 4. Copy & Publish
            publish_stats = await self._generate_and_publish(top_offers)

            # Estatísticas finais
            duration = (datetime.now(timezone.utc) - start_time).total_seconds()

            result = {
                "status": "success",
                "total_offers_collected": len(offers),
                "total_offers_ranked": len(top_offers),
                "persistence": persist_stats,
                "publishing": publish_stats,
                "duration_seconds": round(duration, 2),
            }

            logger.info("pipeline_complete", **result)
            return result

        except Exception as e:
            logger.error("pipeline_failed", error=str(e), exc_info=True)
            return {
                "status": "failed",
                "error": str(e),
                "duration_seconds": (
                    datetime.now(timezone.utc) - start_time
                ).total_seconds(),
            }

    async def run_once(self) -> dict:
        """Executa pipeline uma vez (sem DB para MVP)."""
        return await self.run(use_db=False)

    async def run_with_db(self) -> dict:
        """Executa pipeline com persistência em banco."""
        return await self.run(use_db=True)


# Instância global
_pipeline: Optional[OfferPipeline] = None


def get_offer_pipeline(use_db: bool = False) -> OfferPipeline:
    """Retorna instância do pipeline."""
    global _pipeline
    if _pipeline is None:
        _pipeline = OfferPipeline(use_db=use_db)
    return _pipeline
