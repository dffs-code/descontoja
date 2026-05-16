"""
Alembic env.py — configurado para ler DATABASE_URL do .env
e detectar modelos automaticamente via SQLAlchemy metadata.
"""

import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# Garante que o root do projeto está no path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import settings  # noqa: E402
from app.db.base import Base  # noqa: E402
import app.db.models  # noqa: F401 — importa models para registrar no metadata

# ─── Config Alembic ───────────────────────────────────────────────────────────

config = context.config

# Lê logging do alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Injeta DATABASE_URL do nosso settings
config.set_main_option("sqlalchemy.url", settings.database_url)

# Metadata dos nossos models — autogenerate compara com o banco
target_metadata = Base.metadata


# ─── Funções de migração ──────────────────────────────────────────────────────


def run_migrations_offline() -> None:
    """Gera SQL sem conexão real (útil para review de migrations)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Aplica migrations com conexão real."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,            # detecta mudança de tipo de coluna
            compare_server_default=True,  # detecta mudança de defaults
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
