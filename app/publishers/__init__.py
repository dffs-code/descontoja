"""
Publishers module — Publicação em múltiplos canais.

Atualmente: Telegram
Futuro: WhatsApp, Discord, etc.

Usage:
    from app.publishers import get_telegram_publisher
    
    publisher = get_telegram_publisher()
    message_id = await publisher.publish_offer(offer, copy)
"""

from app.publishers.telegram import TelegramPublisher, get_telegram_publisher

__all__ = ["TelegramPublisher", "get_telegram_publisher"]
