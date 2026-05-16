from functools import lru_cache
from typing import Dict

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_env: str = "development"
    app_debug: bool = False
    app_secret_key: str = "change-me"

    # Database
    database_url: str = "postgresql://achadinhos:achadinhos@localhost:5432/achadinhos"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Telegram
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Amazon PA-API
    amazon_access_key: str = ""
    amazon_secret_key: str = ""
    amazon_associate_tag: str = ""
    amazon_country: str = "BR"

    # Scheduler
    pipeline_interval_minutes: int = 15
    max_offers_per_run: int = 10

    # Ranking weights
    score_weight_discount: float = 0.4
    score_weight_rating: float = 0.2
    score_weight_category: float = 0.2
    score_weight_freshness: float = 0.2
    min_score_threshold: float = 0.3
    min_discount_percent: float = 10.0

    # Category weights (raw string from env, parsed below)
    category_weights: str = "eletronicos:1.0,informatica:0.9,smartphones:0.95,games:0.85,casa:0.7,moda:0.6"

    # RSS
    rss_feeds: str = ""

    # Scraper
    scraper_sites: str = ""

    # Cooldown
    telegram_cooldown_minutes: int = 60

    @property
    def category_weights_dict(self) -> Dict[str, float]:
        result: Dict[str, float] = {}
        if not self.category_weights:
            return result
        for pair in self.category_weights.split(","):
            pair = pair.strip()
            if ":" in pair:
                key, val = pair.split(":", 1)
                try:
                    result[key.strip().lower()] = float(val.strip())
                except ValueError:
                    pass
        return result

    @property
    def rss_feeds_list(self) -> list[str]:
        if not self.rss_feeds:
            return []
        return [f.strip() for f in self.rss_feeds.split(",") if f.strip()]

    @property
    def scraper_sites_list(self) -> list[str]:
        if not self.scraper_sites:
            return []
        return [s.strip() for s in self.scraper_sites.split(",") if s.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
