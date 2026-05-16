"""
Ranking module — seleção de melhores ofertas via heurística configurável.

Usage:
    from app.ranking import get_ranking_engine
    
    engine = get_ranking_engine()
    top_offers = engine.select_top(offers, top_n=5)
"""

from app.ranking.engine import RankingEngine, get_ranking_engine

__all__ = ["RankingEngine", "get_ranking_engine"]
