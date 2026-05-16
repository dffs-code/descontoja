"""
Testes unitários dos models e schemas.
Não requerem banco de dados — testam lógica pura.
"""

import pytest
from datetime import datetime, timezone


# ─── Models ───────────────────────────────────────────────────────────────────


def test_product_discount_percent_computed():
    """discount_percent é calculado quando discount é None."""
    from app.db.models import Product

    p = Product(
        source="amazon",
        external_id="B001",
        title="Produto teste",
        price=80.0,
        original_price=100.0,
        affiliate_url="https://amzn.to/xxx",
    )
    assert p.discount_percent == 20.0


def test_product_discount_percent_explicit():
    """discount_percent usa campo explícito quando preenchido."""
    from app.db.models import Product

    p = Product(
        source="amazon",
        external_id="B002",
        title="Produto",
        price=50.0,
        original_price=100.0,
        discount=55.0,  # explícito
        affiliate_url="https://amzn.to/xxx",
    )
    assert p.discount_percent == 55.0


def test_product_savings():
    """savings retorna a economia em reais."""
    from app.db.models import Product

    p = Product(
        source="amazon",
        external_id="B003",
        title="Produto",
        price=149.90,
        original_price=299.90,
        affiliate_url="https://amzn.to/xxx",
    )
    assert p.savings == round(299.90 - 149.90, 2)


def test_product_no_original_price():
    """Sem original_price, discount_percent e savings são None."""
    from app.db.models import Product

    p = Product(
        source="rss",
        external_id="R001",
        title="Produto",
        price=50.0,
        affiliate_url="https://exemplo.com",
    )
    assert p.discount_percent is None
    assert p.savings is None


# ─── Schemas ──────────────────────────────────────────────────────────────────


def test_product_create_schema_valid():
    from app.schemas.schemas import ProductCreate

    data = ProductCreate(
        source="amazon",
        external_id="B004",
        title="Fone Bluetooth",
        price=199.90,
        original_price=399.90,
        affiliate_url="https://amzn.to/abc",
        category="eletronicos",
        rating=4.5,
    )
    assert data.source == "amazon"
    assert data.price == 199.90


def test_product_create_schema_invalid_price():
    from pydantic import ValidationError
    from app.schemas.schemas import ProductCreate

    with pytest.raises(ValidationError):
        ProductCreate(
            source="amazon",
            external_id="B005",
            title="Produto",
            price=-10.0,  # inválido
            affiliate_url="https://amzn.to/abc",
        )


def test_channel_create_schema_invalid_type():
    from pydantic import ValidationError
    from app.schemas.schemas import ChannelCreate

    with pytest.raises(ValidationError):
        ChannelCreate(name="meu_canal", channel_type="tiktok")  # inválido


def test_channel_create_schema_valid():
    from app.schemas.schemas import ChannelCreate

    c = ChannelCreate(
        name="canal_teste",
        channel_type="telegram",
        telegram_chat_id="-100123456",
        cooldown_minutes=30,
    )
    assert c.cooldown_minutes == 30


# ─── Config ───────────────────────────────────────────────────────────────────


def test_settings_category_weights_dict():
    from app.core.config import Settings

    s = Settings(
        category_weights="eletronicos:1.0,games:0.85",
        _env_file=None,
    )
    d = s.category_weights_dict
    assert d["eletronicos"] == 1.0
    assert d["games"] == 0.85


def test_settings_rss_feeds_list():
    from app.core.config import Settings

    s = Settings(
        rss_feeds="https://a.com/feed,https://b.com/rss",
        _env_file=None,
    )
    feeds = s.rss_feeds_list
    assert len(feeds) == 2
    assert "https://a.com/feed" in feeds
