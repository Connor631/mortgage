from datetime import date, datetime

from flask import Blueprint, render_template, request, redirect, url_for, flash, session

from . import db
from .calculator import calculate_combined_plan, calculate_combined_plan_with_prepayment, calc_year_stats
from .email_service import send_subscription_test_email
from .models import LoanRequest, RepaymentSchedule, Subscription, Prepayment, SystemConfig, User
from config import config


main_bp = Blueprint("main", __name__)


def _parse_float(value: str | None) -> float:
    try:
        return float(value) if value is not None and value != "" else 0.0
    except ValueError:
        return 0.0


def _parse_int(value: str | None) -> int | None:
    try:
        return int(value) if value is not None and value != "" else None
    except ValueError:
        return None


@main_bp.route("/", methods=["GET", "POST"])
def index():
    result = None
    year_stats = None
    form_data: dict[str, str] = {}

    if request.method == "GET":
        pending_form_data = session.pop("pending_subscription_form_data", None)
        if isinstance(pending_form_data, dict):
            form_data = {str(k): str(v) for k, v in pending_form_data.items()}
            flash("已恢复你刚才提交的订阅参数，请检查后重新提交。", "success")

    if request.method == "POST":
        form_data = request.form.to_dict()

        loan_type = request.form.get("loan_type", "commercial")
        repayment_type = request.form.get("repayment_type", "equal_payment")

        commercial_principal = _parse_float(request.form.get("commercial_principal"))
        commercial_annual_rate = _parse_float(request.form.get("commercial_annual_rate"))
        commercial_years = _parse_int(request.form.get("commercial_years"))

        fund_principal = _parse_float(request.form.get("fund_principal"))
        fund_annual_rate = _parse_float(request.form.get("fund_annual_rate"))
        fund_years = _parse_int(request.form.get("fund_years"))

        # 可选的提前还款参数
        prepay_date_str = request.form.get("prepay_date") or ""
        prepay_amount_fund = _parse_float(request.form.get("prepay_amount_fund"))
        prepay_amount_commercial = _parse_float(request.form.get("prepay_amount_commercial"))
        prepay_type = request.form.get("prepay_type", "reduce_payment")
        prepay_new_years = _parse_int(request.form.get("prepay_new_years"))
        prepay_date: date | None = None

        start_date_str = request.form.get("start_date")
        monthly_due_day = _parse_int(request.form.get("monthly_due_day")) or 1

        user_email = request.form.get("user_email") or None
        subscribe = request.form.get("subscribe") == "on"
        subscription_confirm_code = request.form.get("subscription_confirm_code") or ""
        current_username = session.get("auth_username")

        auth_enabled = bool(getattr(config, "auth", None) and config.auth.enabled)
        auth_ok = True
        if auth_enabled:
            auth_ok = bool(current_username)

        expected_confirm_code = (config.subscription.confirm_code or "").strip()
        confirm_ok = expected_confirm_code != "" and subscription_confirm_code == expected_confirm_code

        should_persist_subscription_details = subscribe and user_email and auth_ok and confirm_ok

        if subscribe and user_email and not should_persist_subscription_details:
            if not auth_ok:
                session["pending_subscription_form_data"] = form_data
                flash("请先登录后再提交订阅。", "error")
                return redirect(url_for("main.login", next=url_for("main.index")))
            elif expected_confirm_code == "":
                flash("系统未配置订阅确认码，当前无法写入订阅。", "error")
            else:
                flash("确认码不正确，订阅不会写入数据库。", "error")

        if not start_date_str:
            flash("请填写放款日期", "error")
            return redirect(url_for("main.index"))

        try:
            start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
        except ValueError:
            flash("放款日期格式错误", "error")
            return redirect(url_for("main.index"))

        # 计算还款计划：若未填写提前还款，则使用原逻辑；否则调用带提前还款的版本
        if prepay_date_str and (prepay_amount_fund > 0 or prepay_amount_commercial > 0):
            try:
                prepay_date = datetime.strptime(prepay_date_str, "%Y-%m-%d").date()
            except ValueError:
                flash("提前还款日期格式错误", "error")
                return redirect(url_for("main.index"))

            calc = calculate_combined_plan_with_prepayment(
                loan_type=loan_type,
                commercial_principal=commercial_principal,
                commercial_annual_rate=commercial_annual_rate,
                commercial_years=commercial_years,
                fund_principal=fund_principal,
                fund_annual_rate=fund_annual_rate,
                fund_years=fund_years,
                start_date=start_date,
                monthly_due_day=monthly_due_day,
                repayment_type=repayment_type,  # type: ignore[arg-type]
                prepay_date=prepay_date,
                prepay_amount_fund=prepay_amount_fund,
                prepay_amount_commercial=prepay_amount_commercial,
                prepay_type=prepay_type,
                prepay_new_years=prepay_new_years,
            )
        else:
            calc = calculate_combined_plan(
                loan_type=loan_type,
                commercial_principal=commercial_principal,
                commercial_annual_rate=commercial_annual_rate,
                commercial_years=commercial_years,
                fund_principal=fund_principal,
                fund_annual_rate=fund_annual_rate,
                fund_years=fund_years,
                start_date=start_date,
                monthly_due_day=monthly_due_day,
                repayment_type=repayment_type,  # type: ignore[arg-type]
            )

        loan = LoanRequest(
            loan_type=loan_type,
            commercial_principal=commercial_principal,
            commercial_annual_rate=commercial_annual_rate,
            commercial_years=commercial_years,
            fund_principal=fund_principal,
            fund_annual_rate=fund_annual_rate,
            fund_years=fund_years,
            years=None,
            repayment_type=repayment_type,
            start_date=start_date,
            monthly_due_day=monthly_due_day,
            user_email=user_email,
            created_by_username=current_username,
        )
        db.session.add(loan)
        db.session.flush()

        schedules = []
        for row in calc["schedule"]:
            schedules.append(
                RepaymentSchedule(
                    loan_request_id=loan.id,
                    period_index=row["period_index"],
                    due_date=row["due_date"],
                    fund_principal_part=row["fund_principal_part"],
                    fund_interest_part=row["fund_interest_part"],
                    remaining_fund_principal=row["remaining_fund_principal"],
                    commercial_principal_part=row["commercial_principal_part"],
                    commercial_interest_part=row["commercial_interest_part"],
                    remaining_commercial_principal=row["remaining_commercial_principal"],
                    total_principal=row["total_principal"],
                    total_interest=row["total_interest"],
                    total_payment=row["total_payment"],
                )
            )

        # 提前还款明细落库（不影响“未订阅时不保存还款计划明细”的策略）
        if prepay_date is not None and (prepay_amount_fund > 0 or prepay_amount_commercial > 0):
            db.session.add(
                Prepayment(
                    loan_request_id=loan.id,
                    prepay_date=prepay_date,
                    prepay_amount_fund=prepay_amount_fund,
                    prepay_amount_commercial=prepay_amount_commercial,
                    prepay_type=prepay_type,
                    created_by_username=current_username,
                )
            )

        # 仅在“提交订阅”时保存详细还款计划明细
        if should_persist_subscription_details:
            db.session.add_all(schedules)

        if should_persist_subscription_details:
            sub = Subscription(
                email=user_email,
                loan_request_id=loan.id,
                active=True,
                created_by_username=current_username,
            )
            db.session.add(sub)

        db.session.commit()

        if should_persist_subscription_details:
            try:
                send_subscription_test_email(schedules, user_email, date.today())
                flash("订阅已保存，测试邮件已发送（请检查收件箱/垃圾箱）", "success")
            except Exception:
                flash("订阅已保存，但测试邮件发送失败：请检查 SMTP 配置/网络/授权码", "error")

        today = date.today()
        year_stats = calc_year_stats(calc["schedule"], today)
        result = {
            "summary": calc["summary"],
            "schedule": calc["schedule"],
            "loan_id": loan.id,
            "loan_type": loan_type,
        }

    return render_template("index.html", result=result, year_stats=year_stats, form_data=form_data)


@main_bp.route("/settings", methods=["GET", "POST"])
def settings():
    auth_enabled = bool(getattr(config, "auth", None) and config.auth.enabled)
    if auth_enabled and not session.get("auth_username"):
        flash("请先登录后访问调度配置。", "error")
        return redirect(url_for("main.login"))

    if request.method == "POST":
        cron_expr = request.form.get("cron_expr", "")
        key = "cron_expr"
        cfg = SystemConfig.query.filter_by(key=key).first()
        if cfg is None:
            cfg = SystemConfig(key=key, value=cron_expr, updated_by_username=session.get("auth_username"))
            db.session.add(cfg)
        else:
            cfg.value = cron_expr
            cfg.updated_by_username = session.get("auth_username")
        db.session.commit()
        flash("配置已保存", "success")

    cron_cfg = SystemConfig.query.filter_by(key="cron_expr").first()
    cron_expr_value = cron_cfg.value if cron_cfg else ""
    return render_template("settings.html", cron_expr=cron_expr_value)


@main_bp.route("/login", methods=["GET", "POST"])
def login():
    # 若未启用鉴权，则登录页面仍可用，但订阅时不会强制。
    if request.method == "POST":
        username = request.form.get("username") or ""
        password = request.form.get("password") or ""

        matched_user = User.query.filter_by(username=username, active=True).first()
        if matched_user is None or matched_user.password != password:
            flash("用户名或密码错误。", "error")
            return render_template("login.html")

        session["auth_username"] = username
        if session.get("pending_subscription_form_data"):
            next_url = url_for("main.index")
        else:
            next_url = request.args.get("next") or url_for("main.index")
        return redirect(next_url)

    return render_template("login.html")


@main_bp.route("/logout")
def logout():
    session.pop("auth_username", None)
    return redirect(url_for("main.index"))

