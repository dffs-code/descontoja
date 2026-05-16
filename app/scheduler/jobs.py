"""
Scheduler — Agendamento de jobs via APScheduler.

Roda o pipeline a cada N minutos (configurável).

Pode usar:
  1. APScheduler local (in-process) — simples, para MVP
  2. Celery Beat — distribuído, para produção

Configure via .env:
    PIPELINE_INTERVAL_MINUTES=15
    SCHEDULER_BACKEND=local (ou "celery")
"""

from datetime import datetime, timezone
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.offer_pipeline import get_offer_pipeline

logger = get_logger(__name__)
settings = get_settings()


class SchedulerManager:
    """Gerenciador de scheduler de jobs."""

    def __init__(self, interval_minutes: int = 15, use_db: bool = False):
        self.interval_minutes = interval_minutes
        self.use_db = use_db
        self.scheduler: Optional[BackgroundScheduler] = None
        self.pipeline = get_offer_pipeline(use_db=use_db)

    # ── Job ────────────────────────────────────────────────────────────────────

    def _job_run_pipeline(self):
        """
        Job: Executa pipeline periodicamente.

        Executado por APScheduler em background thread.
        """
        import asyncio

        try:
            logger.info(
                "scheduler_job_start",
                timestamp=datetime.now(timezone.utc).isoformat(),
            )

            # Executar pipeline
            result = asyncio.run(self.pipeline.run(use_db=self.use_db))

            logger.info("scheduler_job_complete", **result)

        except Exception as e:
            logger.error("scheduler_job_failed", error=str(e), exc_info=True)

    # ── Start/Stop ─────────────────────────────────────────────────────────────

    def start(self) -> bool:
        """
        Inicia scheduler.

        Returns:
            True se iniciou com sucesso
        """
        try:
            if self.scheduler and self.scheduler.running:
                logger.warning("scheduler_already_running")
                return True

            self.scheduler = BackgroundScheduler(daemon=True)

            # Agendar job
            self.scheduler.add_job(
                self._job_run_pipeline,
                trigger=IntervalTrigger(minutes=self.interval_minutes),
                id="run_offer_pipeline",
                name=f"Run Offer Pipeline (every {self.interval_minutes} min)",
                replace_existing=True,
                coalesce=True,  # se perder um job, não executar múltiplos
                max_instances=1,  # apenas 1 instância do job
            )

            self.scheduler.start()

            logger.info(
                "scheduler_started",
                interval_minutes=self.interval_minutes,
                use_db=self.use_db,
            )

            return True

        except Exception as e:
            logger.error("scheduler_failed_to_start", error=str(e))
            return False

    def stop(self) -> bool:
        """
        Para o scheduler.

        Returns:
            True se parou com sucesso
        """
        try:
            if not self.scheduler or not self.scheduler.running:
                logger.warning("scheduler_not_running")
                return True

            self.scheduler.shutdown(wait=True)
            logger.info("scheduler_stopped")
            return True

        except Exception as e:
            logger.error("scheduler_failed_to_stop", error=str(e))
            return False

    def is_running(self) -> bool:
        """Verifica se scheduler está rodando."""
        return self.scheduler is not None and self.scheduler.running

    # ── Info ───────────────────────────────────────────────────────────────────

    def get_jobs(self) -> list:
        """Retorna lista de jobs agendados."""
        if not self.scheduler:
            return []

        return [
            {
                "id": job.id,
                "name": job.name,
                "trigger": str(job.trigger),
                "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
            }
            for job in self.scheduler.get_jobs()
        ]

    def get_status(self) -> dict:
        """Retorna status do scheduler."""
        return {
            "running": self.is_running(),
            "interval_minutes": self.interval_minutes,
            "use_db": self.use_db,
            "jobs": self.get_jobs(),
        }


# ── Scheduler Global ───────────────────────────────────────────────────────────

_scheduler: Optional[SchedulerManager] = None


def get_scheduler(
    interval_minutes: int = None, use_db: bool = False
) -> SchedulerManager:
    """
    Retorna instância global do scheduler.

    Args:
        interval_minutes: Intervalo em minutos (padrão: settings)
        use_db: Se deve usar banco de dados

    Returns:
        SchedulerManager
    """
    global _scheduler

    if interval_minutes is None:
        interval_minutes = settings.pipeline_interval_minutes

    if _scheduler is None:
        _scheduler = SchedulerManager(
            interval_minutes=interval_minutes, use_db=use_db
        )

    return _scheduler


def start_scheduler(use_db: bool = False) -> bool:
    """Inicia o scheduler global."""
    scheduler = get_scheduler(use_db=use_db)
    return scheduler.start()


def stop_scheduler() -> bool:
    """Para o scheduler global."""
    scheduler = get_scheduler()
    return scheduler.stop()


def get_scheduler_status() -> dict:
    """Retorna status do scheduler global."""
    scheduler = get_scheduler()
    return scheduler.get_status()
