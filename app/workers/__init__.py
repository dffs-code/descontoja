"""
Workers module — Execução assíncrona com Celery.

Tasks disponíveis:
  - run_offer_pipeline: Pipeline completo
  - health_check: Health check
  - collect_and_rank: Apenas coleta e ranking

Usage:
    from app.workers.tasks import run_offer_pipeline_task
    
    result = run_offer_pipeline_task.delay(use_db=True)
"""

from app.workers.tasks import (
    run_offer_pipeline_task,
    health_check_task,
    collect_and_rank_task,
    get_celery_app,
)

__all__ = [
    "run_offer_pipeline_task",
    "health_check_task",
    "collect_and_rank_task",
    "get_celery_app",
]