"""
Ranking Engine — Calcula score heurístico para seleção de melhores ofertas.

Fórmula:
    score = (discount * 0.4) + (rating * 0.2) + (category_weight * 0.2) + (freshness * 0.2)

Todos os fatores são normalizados para 0-1.

Configuração via .env:
    SCORE_WEIGHT_DISCOUNT=0.4
    SCORE_WEIGHT_RATING=0.2
    SCORE_WEIGHT_CATEGORY=0.2
    SCORE_WEIGHT_FRESHNESS=0.2
    MIN_SCORE_THRESHOLD=0.3
    MIN_DISCOUNT_PERCENT=10.0
    CATEGORY_WEIGHTS=eletronicos:1.0,informatica:0.9,smartphones:0.95,...
"""

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.schemas import OfferData

logger = get_logger(__name__)

settings = get_settings()


class RankingEngine:
    """Motor de ranking heurístico de ofertas."""

    def __init__(self):
        self.weight_discount = settings.score_weight_discount
        self.weight_rating = settings.score_weight_rating
        self.weight_category = settings.score_weight_category
        self.weight_freshness = settings.score_weight_freshness
        self.min_score_threshold = settings.min_score_threshold
        self.min_discount_percent = settings.min_discount_percent
        self.category_weights = settings.category_weights_dict

        # Validar que os pesos somam ~1.0
        total_weight = (
            self.weight_discount
            + self.weight_rating
            + self.weight_category
            + self.weight_freshness
        )
        if not (0.99 <= total_weight <= 1.01):
            logger.warning(
                "ranking_weights_invalid",
                total=total_weight,
                expected=1.0,
            )

    # ── Normalização ────────────────────────────────────────────────────────────

    def _normalize_discount(self, discount_percent: Optional[float]) -> float:
        """
        Normaliza desconto para 0-1.

        0% → 0.0
        100% → 1.0
        """
        if discount_percent is None or discount_percent < 0:
            return 0.0
        if discount_percent >= 100:
            return 1.0
        # Suavizar: mínimo 10%, máximo 100%
        # 10% → 0.0, 100% → 1.0
        min_pct = self.min_discount_percent
        if discount_percent < min_pct:
            return 0.0
        return min((discount_percent - min_pct) / (100 - min_pct), 1.0)

    def _normalize_rating(self, rating: Optional[float]) -> float:
        """
        Normaliza rating para 0-1.

        0 stars → 0.0
        5 stars → 1.0
        """
        if rating is None or rating < 0:
            return 0.0
        if rating >= 5:
            return 1.0
        return rating / 5.0

    def _get_category_weight(self, category: Optional[str]) -> float:
        """
        Retorna peso da categoria.

        Padrão: 0.7 (categoria desconhecida)
        """
        if not category:
            return 0.7
        category_lower = category.lower().strip()
        return self.category_weights.get(category_lower, 0.7)

    def _normalize_freshness(
        self, collected_at: datetime, now: Optional[datetime] = None
    ) -> float:
        """
        Normaliza freshness (quanto mais recente, melhor).

        Ofertas de hoje → 1.0
        Ofertas de 7 dias atrás → 0.0
        """
        if now is None:
            now = datetime.now(timezone.utc)

        # Garantir timezone-aware
        if collected_at.tzinfo is None:
            collected_at = collected_at.replace(tzinfo=timezone.utc)

        age = now - collected_at
        freshness_days = age.total_seconds() / 86400  # segundos em um dia

        # Decay linear: 7 dias de halflife
        decay_days = 7.0
        freshness = max(1.0 - (freshness_days / decay_days), 0.0)
        return min(freshness, 1.0)

    # ── Scoring ─────────────────────────────────────────────────────────────────

    def calculate_score(
        self, offer: OfferData, now: Optional[datetime] = None
    ) -> float:
        """
        Calcula score heurístico para uma oferta.

        Returns:
            Score entre 0 e 1.
        """
        # Normalizar cada fator
        norm_discount = self._normalize_discount(offer.discount_percent)
        norm_rating = self._normalize_rating(offer.rating)
        norm_category = self._get_category_weight(offer.category)
        norm_freshness = self._normalize_freshness(offer.collected_at, now)

        # Aplicar pesos
        score = (
            (norm_discount * self.weight_discount)
            + (norm_rating * self.weight_rating)
            + (norm_category * self.weight_category)
            + (norm_freshness * self.weight_freshness)
        )

        logger.debug(
            "ranking_score_calculated",
            offer_id=offer.external_id,
            source=offer.source,
            score=round(score, 3),
            norm_discount=round(norm_discount, 2),
            norm_rating=round(norm_rating, 2),
            norm_category=round(norm_category, 2),
            norm_freshness=round(norm_freshness, 2),
        )

        return score

    def rank(
        self,
        offers: List[OfferData],
        apply_threshold: bool = True,
        now: Optional[datetime] = None,
    ) -> List[tuple[OfferData, float]]:
        """
        Rankeia ofertas por score.

        Returns:
            Lista de (oferta, score) ordenada por score (desc).
        """
        if not offers:
            return []

        scored_offers = [
            (offer, self.calculate_score(offer, now)) for offer in offers
        ]

        # Filtrar por threshold mínimo de score
        if apply_threshold:
            scored_offers = [
                (o, s)
                for o, s in scored_offers
                if s >= self.min_score_threshold
            ]

        # Ordenar por score (descending)
        scored_offers.sort(key=lambda x: x[1], reverse=True)

        logger.info(
            "ranking_complete",
            total_offers=len(offers),
            qualified_offers=len(scored_offers),
            threshold=self.min_score_threshold,
        )

        return scored_offers

    def select_top(
        self,
        offers: List[OfferData],
        top_n: int = 5,
        apply_threshold: bool = True,
        now: Optional[datetime] = None,
    ) -> List[OfferData]:
        """
        Seleciona as top N ofertas.

        Returns:
            Lista das melhores ofertas.
        """
        ranked = self.rank(offers, apply_threshold=apply_threshold, now=now)
        top_offers = [offer for offer, _score in ranked[:top_n]]

        logger.info(
            "ranking_top_selected",
            requested=top_n,
            selected=len(top_offers),
            qualified=len(ranked),
        )

        return top_offers

    def get_scored_offers(
        self,
        offers: List[OfferData],
        apply_threshold: bool = True,
        now: Optional[datetime] = None,
    ) -> List[dict]:
        """
        Retorna ofertas com scores em formato dict para API/logs.

        Returns:
            Lista de dicts com {offer, score, normalized_factors}
        """
        ranked = self.rank(offers, apply_threshold=apply_threshold, now=now)
        result = []

        for offer, score in ranked:
            now = now or datetime.now(timezone.utc)
            result.append(
                {
                    "offer": offer,
                    "score": round(score, 3),
                    "normalized_factors": {
                        "discount": round(
                            self._normalize_discount(offer.discount_percent), 2
                        ),
                        "rating": round(self._normalize_rating(offer.rating), 2),
                        "category": round(
                            self._get_category_weight(offer.category), 2
                        ),
                        "freshness": round(
                            self._normalize_freshness(offer.collected_at, now), 2
                        ),
                    },
                }
            )

        return result


# Instância global (singleton-like)
_engine: Optional[RankingEngine] = None


def get_ranking_engine() -> RankingEngine:
    """Retorna instância do ranking engine."""
    global _engine
    if _engine is None:
        _engine = RankingEngine()
    return _engine
