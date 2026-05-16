"""
Copy Generator — Gera texto promocional para Telegram.

Atualmente: Template heurístico local.
Preparado para: Integração com OpenAI API.

Formato padrão:
    🔥 X% OFF
    {título resumido}
    De R$ Y por R$ Z
    ✅ benefício 1
    ✅ benefício 2
    🛒 Confira: {link}

Fallback automático em caso de falha na LLM.
"""

import asyncio
import os
from typing import List, Optional

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.schemas import OfferData

logger = get_logger(__name__)

settings = get_settings()


class CopyGenerator:
    """Gerador de copy promocional."""

    def __init__(self):
        self.use_llm = bool(settings.openai_api_key)
        self.llm_model = settings.openai_model

    # ── Template Local (Heurístico) ──────────────────────────────────────────

    def _extract_benefits_from_title(self, title: str) -> List[str]:
        """
        Extrai benefícios do título via heurística.

        Ex: "Smartphone Samsung Galaxy S24 Ultra 256GB Preto"
        → ["Samsung Galaxy S24 Ultra", "256GB", "Preto"]
        """
        parts = title.split()
        benefits = []

        # Keywords de especificações
        spec_keywords = ["gb", "inch", "w", "khz", "rpm", "mp"]

        for part in parts:
            # Remover caracteres especiais mas manter o valor
            clean_part = part.rstrip(".,")

            # Detectar specs (GB, polegadas, etc)
            if any(clean_part.lower().endswith(kw) for kw in spec_keywords):
                benefits.append(clean_part)
            # Cores comuns
            elif clean_part.lower() in [
                "preto",
                "branco",
                "azul",
                "vermelho",
                "rosa",
                "cinza",
                "dourado",
                "silver",
                "gold",
                "black",
                "white",
            ]:
                benefits.append(clean_part)
            # Marcas conhecidas (primeiros 2-3 tokens geralmente)
            elif part in ["Samsung", "Apple", "LG", "Sony", "Motorola", "Xiaomi", "ASUS", "Corsair"]:
                if clean_part not in benefits:
                    benefits.append(clean_part)

        return benefits[:2]  # Máx 2 benefícios extraídos automaticamente

    def _format_price_br(self, price: float) -> str:
        """Formata preço em R$ PT-BR: 1500.50 → R$ 1.500,50"""
        parts = f"{price:.2f}".split(".")
        reais = parts[0]
        centavos = parts[1]

        # Adicionar separador de milhares
        reais_formatted = ""
        for i, digit in enumerate(reversed(reais)):
            if i > 0 and i % 3 == 0:
                reais_formatted = "." + reais_formatted
            reais_formatted = digit + reais_formatted

        return f"R$ {reais_formatted},{centavos}"

    def _truncate_title(self, title: str, max_len: int = 50) -> str:
        """Trunca título para caber bem no Telegram."""
        if len(title) <= max_len:
            return title
        return title[:max_len].rsplit(" ", 1)[0] + "..."

    def generate_local(self, offer: OfferData) -> str:
        """
        Gera copy usando template heurístico local.

        Returns:
            String formatada pronta para Telegram.
        """
        discount_pct = offer.discount_percent or 0
        formatted_discount = int(discount_pct) if discount_pct == int(discount_pct) else f"{discount_pct:.1f}"

        # Título
        title_short = self._truncate_title(offer.title, 50)

        # Benefícios
        benefits = self._extract_benefits_from_title(offer.title)
        if not benefits:
            benefits = ["Oferta exclusiva", "Produto premium"]

        # Preços
        price_current = self._format_price_br(offer.price)
        price_original = (
            self._format_price_br(offer.original_price)
            if offer.original_price
            else None
        )

        # Economias
        savings = offer.savings
        savings_str = f"Economize {self._format_price_br(savings)}" if savings else "Economize bastante!"

        # Montar copy
        copy = f"""🔥 {formatted_discount}% OFF

{title_short}

"""
        if price_original:
            copy += f"De {price_original} por {price_current}\n"
        else:
            copy += f"Apenas {price_current}\n"

        copy += f"{savings_str}\n\n"

        # Benefícios
        for benefit in benefits:
            copy += f"✅ {benefit}\n"

        # Link
        copy += f"\n🛒 Confira:\n{offer.affiliate_url}"

        logger.debug(
            "copy_generated_local",
            source=offer.source,
            external_id=offer.external_id,
            title=offer.title[:30],
            copy_len=len(copy),
        )

        return copy

    # ── LLM (Preparado para depois) ──────────────────────────────────────────

    async def _generate_with_llm(self, offer: OfferData) -> Optional[str]:
        """
        Gera copy usando OpenAI API.

        TODO: Implementar após validar MVP local.

        Returns:
            Copy gerada pela LLM ou None em caso de erro.
        """
        if not self.use_llm:
            return None

        try:
            import openai

            client = openai.AsyncOpenAI(api_key=settings.openai_api_key)

            prompt = f"""Gere um texto promocional para Telegram em PT-BR, curto e atrativo.

Produto: {offer.title}
Preço: R$ {offer.price:.2f}
Preço Original: R$ {offer.original_price:.2f} se aplicável
Desconto: {offer.discount_percent}%
Link: {offer.affiliate_url}

Formato esperado:
🔥 X% OFF
{{título curto}}
De R$ Y por R$ Z
✅ benefício 1
✅ benefício 2
🛒 Confira: {{link}}

Tom: natural, objetivo, sem exagero publicitário.
Máximo 280 caracteres.
"""

            response = await client.chat.completions.create(
                model=self.llm_model,
                messages=[
                    {
                        "role": "system",
                        "content": "Você é um copywriter especializado em achadinhos para Telegram.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.7,
                max_tokens=300,
                timeout=10,
            )

            copy = response.choices[0].message.content.strip()

            logger.info(
                "copy_generated_llm",
                source=offer.source,
                external_id=offer.external_id,
                copy_len=len(copy),
            )

            return copy

        except Exception as e:
            logger.warning(
                "copy_generation_llm_failed",
                error=str(e),
                fallback="local",
            )
            return None

    # ── Interface Pública ────────────────────────────────────────────────────

    def generate(self, offer: OfferData) -> str:
        """
        Gera copy para oferta.

        Tenta LLM primeiro (se configurado), depois fallback local.

        Returns:
            Copy formatada pronta para Telegram.
        """
        # Por enquanto, sempre usar local (LLM desabilitado)
        # Quando integrar, descomentar try_llm
        return self.generate_local(offer)

    async def generate_async(self, offer: OfferData) -> str:
        """
        Gera copy de forma assíncrona.

        Tenta LLM primeiro, depois fallback local.
        """
        if self.use_llm:
            copy = await self._generate_with_llm(offer)
            if copy:
                return copy

        # Fallback
        return self.generate_local(offer)

    def generate_batch(self, offers: List[OfferData]) -> dict:
        """
        Gera copies para múltiplas ofertas.

        Returns:
            Dict {offer.external_id: copy}
        """
        result = {}
        for offer in offers:
            try:
                copy = self.generate(offer)
                result[offer.external_id] = copy
            except Exception as e:
                logger.warning(
                    "copy_generation_failed",
                    offer_id=offer.external_id,
                    error=str(e),
                )
                result[offer.external_id] = None

        return result

    async def generate_batch_async(self, offers: List[OfferData]) -> dict:
        """Gera copies para múltiplas ofertas de forma assíncrona."""
        tasks = [self.generate_async(offer) for offer in offers]
        copies = await asyncio.gather(*tasks)

        return {offer.external_id: copy for offer, copy in zip(offers, copies)}


# Instância global
_generator: Optional[CopyGenerator] = None


def get_copy_generator() -> CopyGenerator:
    """Retorna instância do gerador de copy."""
    global _generator
    if _generator is None:
        _generator = CopyGenerator()
    return _generator
