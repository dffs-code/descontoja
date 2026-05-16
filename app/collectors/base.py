"""
Base collector class.

Todos os collectors herdam desta classe para interface uniforme.
"""

from abc import ABC, abstractmethod
from typing import List

from app.schemas.schemas import OfferData


class BaseCollector(ABC):
    """Interface base para todos os collectors."""

    name: str = "base"

    @abstractmethod
    def _fetch(self) -> List[OfferData]:
        """Implementação específica do collector."""
        pass

    def collect(self) -> List[OfferData]:
        """Método público para coletar ofertas."""
        try:
            offers = self._fetch()
            # Filtrar válidas
            valid_offers = [o for o in offers if o.is_valid()]
            return valid_offers
        except Exception as e:
            # Log error
            print(f"Erro no collector {self.name}: {e}")
            return []