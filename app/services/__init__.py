"""
Services module — Orquestração de negócio.

Offer Pipeline: Coleta → Ranking → Copy → Publish

Usage:
    from app.services import get_offer_pipeline
    
    pipeline = get_offer_pipeline(use_db=True)
    result = await pipeline.run()
"""

from app.services.offer_pipeline import OfferPipeline, get_offer_pipeline

__all__ = ["OfferPipeline", "get_offer_pipeline"]