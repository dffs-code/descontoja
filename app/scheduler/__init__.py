"""
Scheduler module — Agendamento de jobs periódicos.

Usage:
    from app.scheduler import start_scheduler, get_scheduler_status
    
    start_scheduler(use_db=True)
    status = get_scheduler_status()
    print(status['running'])  # True/False
"""

from app.scheduler.jobs import (
    SchedulerManager,
    get_scheduler,
    start_scheduler,
    stop_scheduler,
    get_scheduler_status,
)

__all__ = [
    "SchedulerManager",
    "get_scheduler",
    "start_scheduler",
    "stop_scheduler",
    "get_scheduler_status",
]