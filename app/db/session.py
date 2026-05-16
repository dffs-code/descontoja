"""
Database session management.

Lazy initialization to avoid import issues and connection timeouts.
"""

from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker


_engine = None
_SessionLocal = None
_logger = None


def _get_settings():
    """Get settings (lazy to avoid circular imports)."""
    from app.core.config import settings
    return settings


def _get_logger():
    """Get logger instance (lazy initialization)."""
    global _logger
    if _logger is None:
        from app.core.logging import get_logger
        _logger = get_logger(__name__)
    return _logger


def get_engine():
    """Get or create the SQLAlchemy engine."""
    global _engine
    if _engine is None:
        settings = _get_settings()
        _engine = create_engine(
            settings.database_url,
            pool_pre_ping=False,
            pool_size=5,
            max_overflow=10,
            pool_timeout=30,
            echo=settings.app_debug,
            connect_args={"connect_timeout": 10},
        )
    return _engine


def get_session_local():
    """Get or create the SessionLocal factory."""
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _SessionLocal


# Backwards compatibility
engine = get_engine
SessionLocal = get_session_local


@contextmanager
def get_db() -> Generator[Session, None, None]:
    """Context manager for DB sessions outside of FastAPI."""
    session_factory = get_session_local()
    db = session_factory()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db_dependency():
    """FastAPI dependency for DB sessions."""
    session_factory = get_session_local()
    db = session_factory()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_connection() -> bool:
    """Check if database is accessible."""
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception as e:
        _get_logger().error("db_connection_failed", error=str(e))
        return False
