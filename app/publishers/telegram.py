"""
Telegram Publisher — Publica ofertas em canal Telegram.

Features:
- Envio com imagem e legenda formatada
- Retry automático com backoff exponencial
- Logging estruturado
- Tratamento de erros
- Respeito a cooldown configurável

Requer:
    TELEGRAM_BOT_TOKEN
    TELEGRAM_CHAT_ID
    TELEGRAM_COOLDOWN_MINUTES
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from telegram import Bot, error
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.schemas import OfferData

logger = get_logger(__name__)

settings = get_settings()


class TelegramPublisher:
    """Publicador de ofertas em Telegram."""

    def __init__(self, bot_token: Optional[str] = None, chat_id: Optional[str] = None):
        self.bot_token = bot_token or settings.telegram_bot_token
        self.chat_id = chat_id or settings.telegram_chat_id
        self.cooldown_minutes = settings.telegram_cooldown_minutes

        if not self.bot_token or not self.chat_id:
            raise ValueError(
                "TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID são obrigatórios"
            )

        self.bot = Bot(token=self.bot_token)

        logger.info(
            "telegram_publisher_initialized",
            chat_id=self.chat_id,
            cooldown_minutes=self.cooldown_minutes,
        )

    # ── Publicação ────────────────────────────────────────────────────────────

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=1, max=10),
        reraise=True,
    )
    async def publish(
        self,
        message: str,
        image_url: Optional[str] = None,
        disable_web_page_preview: bool = True,
    ) -> Optional[int]:
        """
        Publica mensagem em Telegram.

        Args:
            message: Texto da mensagem (suporta Markdown)
            image_url: URL da imagem (opcional)
            disable_web_page_preview: Desabilitar preview de links

        Returns:
            message_id se sucesso, None se falha

        Raises:
            telegram.error.TelegramError: Erro ao enviar
        """
        try:
            if image_url:
                result = await self.bot.send_photo(
                    chat_id=self.chat_id,
                    photo=image_url,
                    caption=message,
                    parse_mode="HTML",  # Suporta formatação básica
                    disable_web_page_preview=disable_web_page_preview,
                )
            else:
                result = await self.bot.send_message(
                    chat_id=self.chat_id,
                    text=message,
                    parse_mode="HTML",
                    disable_web_page_preview=disable_web_page_preview,
                )

            message_id = result.message_id

            logger.info(
                "telegram_message_published",
                message_id=message_id,
                has_image=bool(image_url),
                message_len=len(message),
            )

            return message_id

        except error.Unauthorized:
            logger.error(
                "telegram_unauthorized",
                token_preview=self.bot_token[:10] + "...",
            )
            raise

        except error.BadRequest as e:
            logger.error(
                "telegram_bad_request",
                error=str(e),
            )
            raise

        except error.ChatNotFound:
            logger.error(
                "telegram_chat_not_found",
                chat_id=self.chat_id,
            )
            raise

        except error.TimedOut:
            logger.warning(
                "telegram_timeout",
                retry_attempt="retrying...",
            )
            raise

        except Exception as e:
            logger.error(
                "telegram_unexpected_error",
                error=str(e),
                error_type=type(e).__name__,
            )
            raise

    async def publish_offer(
        self,
        offer: OfferData,
        copy: str,
    ) -> Optional[int]:
        """
        Publica uma oferta formatada.

        Args:
            offer: Dados da oferta
            copy: Texto promotional gerado

        Returns:
            message_id se sucesso, None se falha
        """
        try:
            message_id = await self.publish(
                message=copy,
                image_url=offer.image_url,
                disable_web_page_preview=True,
            )

            logger.info(
                "telegram_offer_published",
                offer_source=offer.source,
                offer_external_id=offer.external_id,
                message_id=message_id,
            )

            return message_id

        except Exception as e:
            logger.error(
                "telegram_offer_publish_failed",
                offer_source=offer.source,
                offer_external_id=offer.external_id,
                error=str(e),
            )
            return None

    # ── Validação de Cooldown ──────────────────────────────────────────────────

    def should_publish(
        self, last_publish_at: Optional[datetime] = None
    ) -> bool:
        """
        Verifica se deve publicar baseado em cooldown.

        Args:
            last_publish_at: Datetime do último envio

        Returns:
            True se pode publicar, False se em cooldown
        """
        if not last_publish_at:
            return True

        now = datetime.now(timezone.utc)
        time_since_last = now - last_publish_at
        cooldown_delta = timedelta(minutes=self.cooldown_minutes)

        can_publish = time_since_last >= cooldown_delta

        if not can_publish:
            remaining = cooldown_delta - time_since_last
            logger.debug(
                "telegram_in_cooldown",
                last_publish=last_publish_at.isoformat(),
                cooldown_minutes=self.cooldown_minutes,
                remaining_seconds=int(remaining.total_seconds()),
            )

        return can_publish

    def time_until_next_publish(
        self, last_publish_at: Optional[datetime] = None
    ) -> timedelta:
        """
        Calcula tempo até próximo envio possível.

        Returns:
            timedelta com tempo restante (0 se pode publicar agora)
        """
        if not last_publish_at:
            return timedelta(0)

        now = datetime.now(timezone.utc)
        cooldown_delta = timedelta(minutes=self.cooldown_minutes)
        time_since_last = now - last_publish_at
        remaining = cooldown_delta - time_since_last

        return max(remaining, timedelta(0))

    # ── Verificação de Configuração ────────────────────────────────────────────

    async def test_connection(self) -> bool:
        """
        Testa conexão com Telegram.

        Returns:
            True se sucesso, False se falha
        """
        try:
            me = await self.bot.get_me()
            logger.info(
                "telegram_connection_test_ok",
                bot_username=me.username,
            )
            return True

        except Exception as e:
            logger.error(
                "telegram_connection_test_failed",
                error=str(e),
            )
            return False

    async def get_chat_info(self) -> Optional[dict]:
        """
        Obtém informações do chat.

        Returns:
            Dict com dados do chat ou None se erro
        """
        try:
            chat = await self.bot.get_chat(chat_id=self.chat_id)
            info = {
                "id": chat.id,
                "title": chat.title,
                "type": chat.type,
                "username": chat.username,
            }
            logger.info("telegram_chat_info_fetched", **info)
            return info

        except Exception as e:
            logger.error(
                "telegram_get_chat_info_failed",
                chat_id=self.chat_id,
                error=str(e),
            )
            return None


# Instância global
_publisher: Optional[TelegramPublisher] = None


def get_telegram_publisher(
    bot_token: Optional[str] = None, chat_id: Optional[str] = None
) -> TelegramPublisher:
    """Retorna instância do Telegram publisher."""
    global _publisher
    if _publisher is None:
        _publisher = TelegramPublisher(bot_token=bot_token, chat_id=chat_id)
    return _publisher
