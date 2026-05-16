"""
Celery tasks — Execução assíncrona de jobs pesados.

Requer:
    CELERY_BROKER_URL (Redis)
    CELERY_RESULT_BACKEND (Redis)

Configure via app.workers.celery.app
"""

from datetime import datetime, timezone

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.offer_pipeline import get_offer_pipeline

logger = get_logger(__name__)
settings = get_settings()


# ── Celery App ─────────────────────────────────────────────────────────────────

def get_celery_app():
    """Cria instância de Celery app (lazy init)."""
    from celery import Celery

    app = Celery("achadinhos")

    # Config
    app.conf.broker_url = settings.redis_url
    app.conf.result_backend = settings.redis_url
    app.conf.task_serializer = "json"
    app.conf.accept_content = ["json"]
    app.conf.result_serializer = "json"
    app.conf.timezone = "UTC"
    app.conf.enable_utc = True
    app.conf.task_track_started = True
    app.conf.task_time_limit = 30 * 60  # 30 min timeout
    app.conf.task_soft_time_limit = 25 * 60  # 25 min soft timeout

    return app


celery_app = get_celery_app()


# ── Tasks ──────────────────────────────────────────────────────────────────────

@celery_app.task(
    name="run_offer_pipeline",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def run_offer_pipeline_task(self, use_db: bool = False):
    """
    Task: Executa pipeline de ofertas.

    Args:
        use_db: Se deve persistir em banco de dados

    Returns:
        Dict com resultado da execução
    """
    import asyncio

    try:
        logger.info("task_pipeline_start", use_db=use_db)

        # Criar e executar pipeline
        pipeline = get_offer_pipeline(use_db=use_db)
        result = asyncio.run(pipeline.run(use_db=use_db))

        logger.info("task_pipeline_success", **result)
        return result

    except Exception as exc:
        logger.error("task_pipeline_failed", error=str(exc))

        # Retry com backoff
        if self.request.retries < self.max_retries:
            logger.info(
                "task_pipeline_retry",
                attempt=self.request.retries + 1,
                max_retries=self.max_retries,
            )
            raise self.retry(exc=exc, countdown=120)  # retry após 2 min
        else:
            logger.error("task_pipeline_max_retries_reached")
            return {"status": "failed", "error": str(exc), "retries_exhausted": True}


@celery_app.task(name="health_check")
def health_check_task():
    """
    Task: Simples health check.

    Útil para validar que Celery/Redis estão funcionando.
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    logger.info("task_health_check", timestamp=timestamp)
    return {
        "status": "ok",
        "timestamp": timestamp,
        "message": "Celery worker is healthy",
    }


@celery_app.task(name="collect_and_rank")
def collect_and_rank_task(use_db: bool = False):
    """
    Task: Apenas coleta e rankeia (sem publicação).

    Útil para testes e debug.
    """
    import asyncio

    try:
        logger.info("task_collect_and_rank_start")

        pipeline = get_offer_pipeline(use_db=use_db)

        # Coletar
        offers = pipeline._collect_offers()
        if not offers:
            return {"status": "no_offers", "count": 0}

        # Rankear
        top_offers = pipeline._rank_offers(offers, top_n=settings.max_offers_per_run)

        logger.info("task_collect_and_rank_success", ranked=len(top_offers))

        # Retornar info das top ofertas
        return {
            "status": "success",
            "total_collected": len(offers),
            "top_ranked": len(top_offers),
            "top_offers": [
                {
                    "source": o.source,
                    "external_id": o.external_id,
                    "title": o.title[:50],
                    "price": o.price,
                    "discount": o.discount_percent,
                }
                for o in top_offers
            ],
        }

    except Exception as exc:
        logger.error("task_collect_and_rank_failed", error=str(exc))
        return {"status": "failed", "error": str(exc)}


# ── Celery Signals ─────────────────────────────────────────────────────────────


@celery_app.task
def on_task_failure(task_id, exc, traceback, args, kwargs, einfo):
    """Signal: Task falhou."""
    logger.error("celery_task_failed", task_id=task_id, exception=str(exc))


@celery_app.task
def on_task_retry(task_id, reason, einfo, args, kwargs):
    """Signal: Task vai retrying."""
    logger.warning("celery_task_retry", task_id=task_id, reason=str(reason))


@celery_app.task
def on_task_success(result, task_id, args, kwargs):
    """Signal: Task foi sucesso."""
    logger.debug("celery_task_success", task_id=task_id)
