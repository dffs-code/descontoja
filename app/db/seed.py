"""
Seed inicial: cria o canal Telegram padrão.

Uso:
    python -m scripts.seed
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import settings
from app.core.logging import get_logger, setup_logging
from app.db.models import Channel, ChannelType
from app.db.session import SessionLocal

setup_logging()
logger = get_logger(__name__)


def seed_channels(db) -> None:
    existing = db.query(Channel).filter_by(name="telegram_principal").first()
    if existing:
        logger.info("channel_already_exists", name="telegram_principal")
        return

    channel = Channel(
        name="telegram_principal",
        channel_type=ChannelType.telegram,
        telegram_chat_id=settings.telegram_chat_id or "CONFIGURE_NO_ENV",
        active=True,
        cooldown_minutes=settings.telegram_cooldown_minutes,
    )
    db.add(channel)
    db.flush()
    logger.info("channel_created", id=channel.id, name=channel.name)


def main() -> None:
    logger.info("seed_start")
    db = SessionLocal()
    try:
        seed_channels(db)
        db.commit()
        logger.info("seed_done")
    except Exception as e:
        db.rollback()
        logger.error("seed_failed", error=str(e))
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
