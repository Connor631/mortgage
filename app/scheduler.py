from datetime import datetime

from . import create_app, db
from .email_service import send_monthly_repayment_for_subscriptions
from .models import Subscription


def run_monthly_job(now: datetime | None = None, *, enforce_hour_check: bool = True) -> None:
    """
    执行一次“订阅邮件发送检查”。

    说明：
    - 建议由外部 cron 或应用内 scheduler 每天固定时刻触发一次。
    - 仅当当前小时为 16 点时才真正发送（发送日 = 每月还款日的次日）。
    """
    current = now or datetime.now()

    # 发送时间要求：每月还款日的次日下午 4 点
    if enforce_hour_check and current.hour != 16:
        db.session.remove()
        return

    subs = Subscription.query.filter_by(active=True).all()
    send_monthly_repayment_for_subscriptions(subs, current)
    db.session.remove()


def run_monthly_job_standalone() -> None:
    app = create_app()
    with app.app_context():
        run_monthly_job(enforce_hour_check=True)


if __name__ == "__main__":
    run_monthly_job_standalone()

