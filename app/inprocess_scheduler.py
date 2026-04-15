import atexit
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler

from .scheduler import run_monthly_job


_scheduler: BackgroundScheduler | None = None
_SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def start_inprocess_scheduler(app) -> None:
    """
    启动进程内定时任务（随 Flask 进程常驻）。

    触发策略：
    - 每天 16:05 触发一次检查；
    - 发送层会再判断“是否命中某笔订阅的每月还款日次日”，并做去重。
    """
    global _scheduler
    if _scheduler is not None:
        return

    # 避免 Flask debug reloader 启动两个调度器进程
    if app.debug and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return

    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")

    def _job_wrapper() -> None:
        with app.app_context():
            # 由 cron 触发时间保证“16:05 运行”；此处关闭小时检查，避免容器时区差异导致误判。
            run_monthly_job(datetime.now(_SHANGHAI_TZ).replace(tzinfo=None), enforce_hour_check=False)

    scheduler.add_job(
        _job_wrapper,
        trigger="cron",
        hour=16,
        minute=5,
        id="monthly_repayment_mail_check",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    scheduler.start()
    _scheduler = scheduler

    atexit.register(_shutdown_scheduler)


def _shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None

