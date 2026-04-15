from datetime import date, datetime, timedelta
from email.mime.text import MIMEText
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
import smtplib
from typing import Iterable, List

from . import db
from .models import Subscription, RepaymentSchedule
from config import config


def _infer_smtp_host(sender: str) -> str:
    sender = (sender or "").strip().lower()
    domain = sender.split("@")[-1] if "@" in sender else ""
    mapping = {
        "163.com": "smtp.163.com",
        "126.com": "smtp.126.com",
        "yeah.net": "smtp.yeah.net",
        "qq.com": "smtp.qq.com",
        "gmail.com": "smtp.gmail.com",
        "outlook.com": "smtp.office365.com",
        "hotmail.com": "smtp.office365.com",
        "live.com": "smtp.office365.com",
    }
    return mapping.get(domain, f"smtp.{domain}" if domain else "")


def send_email(subject: str, to_email: str, html_content: str) -> None:
    sender = (config.smtp.sender or "").strip()
    password = (config.smtp.password or "").strip()
    smtp_host = _infer_smtp_host(sender)
    smtp_port = 465

    if not sender or not password or not smtp_host:
        return

    receiver = to_email

    # 创建一个 multipart message
    message = MIMEMultipart()
    message["From"] = sender
    message["To"] = receiver
    message["Subject"] = subject

    # 正文（HTML）
    message.attach(MIMEText(html_content, "html", "utf-8"))

    # 预留：如需内嵌图片，可按需启用
    # img = MIMEImage(image_bytes)
    # img.add_header("Content-ID", "<image1>")
    # message.attach(img)

    # 通过 SMTP SSL（常见为 465）发送
    with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=60) as server:
        server.login(sender, password)
        server.sendmail(sender, [receiver], message.as_string())


def send_subscription_test_email(
    schedules: List[RepaymentSchedule],
    to_email: str,
    today: date,
) -> None:
    subject = f"订阅测试邮件 - 还款提醒（{today.year}年{today.month}月）"
    # 测试邮件用“当前日期所在月份”作为“当月还款数据”的展示口径
    html = _build_repayment_email_html(schedules, repayment_due_date=today)
    send_email(subject, to_email, html)


def _first_day_of_month(d: date) -> date:
    return date(d.year, d.month, 1)


def _first_day_next_month(d: date) -> date:
    year = d.year + (d.month // 12)
    month = (d.month % 12) + 1
    return date(year, month, 1)


def _build_repayment_email_html(
    schedules: List[RepaymentSchedule],
    *,
    repayment_due_date: date,
) -> str:
    """
    展示口径：
    - 当月还款数据：`repayment_due_date` 所在月份（即“应还日”的月份）
    - 次月需还款数据：当月之后的下一月份
    - 总待还数据：从当月 1 日开始到计划结束的合计（包含当月 + 次月 + 之后）
    """

    repayment_month_start = _first_day_of_month(repayment_due_date)
    next_month_start = _first_day_next_month(repayment_month_start)

    month_rows = [
        s
        for s in schedules
        if s.due_date is not None
        and s.due_date >= repayment_month_start
        and s.due_date < next_month_start
    ]
    next_month_rows = [
        s
        for s in schedules
        if s.due_date is not None and s.due_date >= next_month_start
    ]

    # “次月”只取紧邻的那一个月
    next_month_end = _first_day_next_month(next_month_start)
    next_month_rows = [s for s in next_month_rows if s.due_date < next_month_end]

    pending_total_payment = sum(
        float(s.total_payment or 0.0)
        for s in schedules
        if s.due_date is not None and s.due_date >= repayment_month_start
    )
    month_payment = sum(float(s.total_payment or 0.0) for s in month_rows)
    month_interest = sum(float(s.total_interest or 0.0) for s in month_rows)
    next_month_payment = sum(float(s.total_payment or 0.0) for s in next_month_rows)
    next_month_interest = sum(float(s.total_interest or 0.0) for s in next_month_rows)

    def _rows_to_html(rows: List[RepaymentSchedule]) -> str:
        if not rows:
            return "<tr><td colspan='7'>无</td></tr>"
        return "".join(
            f"""
            <tr>
              <td>{s.period_index}</td>
              <td>{s.due_date}</td>
              <td>{s.fund_principal_part:.2f}</td>
              <td>{s.fund_interest_part:.2f}</td>
              <td>{s.commercial_principal_part:.2f}</td>
              <td>{s.commercial_interest_part:.2f}</td>
              <td>{s.total_payment:.2f}</td>
            </tr>
            """
            for s in rows
        )

    repayment_year = repayment_due_date.year
    repayment_month = repayment_due_date.month

    return f"""
    <html>
      <body>
        <h3>{repayment_year} 年 {repayment_month} 月还款提醒</h3>
        <p>本月应还合计：{month_payment:.2f} 元，其中利息 {month_interest:.2f} 元。</p>
        <p>次月预计应还合计：{next_month_payment:.2f} 元，其中利息 {next_month_interest:.2f} 元。</p>
        <hr>
        <h4>当月还款数据</h4>
        <table border="1" cellspacing="0" cellpadding="4">
          <thead>
            <tr>
              <th>期数</th>
              <th>应还日期</th>
              <th>公积金本金</th>
              <th>公积金利息</th>
              <th>商业本金</th>
              <th>商业利息</th>
              <th>合计应还</th>
            </tr>
          </thead>
          <tbody>
            {_rows_to_html(month_rows)}
          </tbody>
        </table>

        <h4 class="mt-3">次月需还款数据</h4>
        <table border="1" cellspacing="0" cellpadding="4">
          <thead>
            <tr>
              <th>期数</th>
              <th>应还日期</th>
              <th>公积金本金</th>
              <th>公积金利息</th>
              <th>商业本金</th>
              <th>商业利息</th>
              <th>合计应还</th>
            </tr>
          </thead>
          <tbody>
            {_rows_to_html(next_month_rows)}
          </tbody>
        </table>

        <hr>
        <h4>总待还数据</h4>
        <p>从 {repayment_year} 年 {repayment_month} 月 1 日起至计划结束的待还合计：{pending_total_payment:.2f} 元。</p>
      </body>
    </html>
    """


def send_monthly_repayment_for_subscriptions(
    subscriptions: Iterable[Subscription],
    now: datetime,
) -> None:
    send_date = now.date()
    # 发送日 = 应还日的次日
    repayment_due_date = send_date - timedelta(days=1)

    repayment_month_start = _first_day_of_month(repayment_due_date)
    next_month_start = _first_day_next_month(repayment_month_start)

    for sub in subscriptions:
        if not sub.active or not sub.email:
            continue
        if not sub.loan_request:
            continue

        schedules = (
            RepaymentSchedule.query.filter_by(loan_request_id=sub.loan_request_id)
            .order_by(RepaymentSchedule.due_date.asc())
            .all()
        )
        if not schedules:
            continue

        # 只在“每月还款日”的次日发送：避免提前还款（prepayment）插入的额外日期触发额外邮件。
        if sub.loan_request.monthly_due_day != repayment_due_date.day:
            continue

        # 只有当“当月还款日”确实存在于计划中，才发送该月邮件
        if not any(s.due_date == repayment_due_date for s in schedules):
            continue

        month_rows = [
            s
            for s in schedules
            if s.due_date is not None
            and s.due_date >= repayment_month_start
            and s.due_date < next_month_start
        ]
        if not month_rows:
            continue

        # 用该月明细行的 last_notified_at 做去重：同一订阅同一个“还款月份”只发送一次。
        if any(s.last_notified_at is not None for s in month_rows):
            continue

        html = _build_repayment_email_html(schedules, repayment_due_date=repayment_due_date)
        subject = f"还款提醒（{repayment_due_date.year}年{repayment_due_date.month}月）"
        send_email(subject, sub.email, html)

        for s in month_rows:
            s.last_notified_at = now

    db.session.commit()

