from datetime import datetime

from . import db


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class LoanRequest(db.Model):
    __tablename__ = "loan_requests"

    id = db.Column(db.Integer, primary_key=True)

    # 贷款类型：commercial / fund / combined
    loan_type = db.Column(db.String(20), nullable=False)

    # 商业贷款部分
    commercial_principal = db.Column(db.Float, default=0.0)
    commercial_annual_rate = db.Column(db.Float, default=0.0)
    commercial_years = db.Column(db.Integer, nullable=True)

    # 公积金贷款部分
    fund_principal = db.Column(db.Float, default=0.0)
    fund_annual_rate = db.Column(db.Float, default=0.0)
    fund_years = db.Column(db.Integer, nullable=True)

    # 若两部分年限相同，可以统一用 years
    years = db.Column(db.Integer, nullable=True)

    # 等额本息 / 等额本金
    repayment_type = db.Column(db.String(20), nullable=False)

    # 贷款起始日与每月还款日（1-31）
    start_date = db.Column(db.Date, nullable=False)
    monthly_due_day = db.Column(db.Integer, nullable=False)

    # 订阅邮箱（可选）
    user_email = db.Column(db.String(255), nullable=True)
    created_by_username = db.Column(db.String(100), nullable=True)

    # 预留字段：渠道、备注、扩展 JSON
    channel = db.Column(db.String(50), nullable=True)
    remark = db.Column(db.String(255), nullable=True)
    extra_json = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    schedules = db.relationship("RepaymentSchedule", backref="loan_request", lazy=True)
    subscriptions = db.relationship("Subscription", backref="loan_request", lazy=True)
    prepayments = db.relationship("Prepayment", backref="loan_request", lazy=True)


class RepaymentSchedule(db.Model):
    __tablename__ = "repayment_schedules"

    id = db.Column(db.Integer, primary_key=True)
    loan_request_id = db.Column(db.Integer, db.ForeignKey("loan_requests.id"), nullable=False)

    period_index = db.Column(db.Integer, nullable=False)
    due_date = db.Column(db.Date, nullable=False)

    # 公积金部分
    fund_principal_part = db.Column(db.Float, default=0.0)
    fund_interest_part = db.Column(db.Float, default=0.0)
    remaining_fund_principal = db.Column(db.Float, default=0.0)

    # 商业部分
    commercial_principal_part = db.Column(db.Float, default=0.0)
    commercial_interest_part = db.Column(db.Float, default=0.0)
    remaining_commercial_principal = db.Column(db.Float, default=0.0)

    # 合计
    total_principal = db.Column(db.Float, default=0.0)
    total_interest = db.Column(db.Float, default=0.0)
    total_payment = db.Column(db.Float, default=0.0)

    # 最近一次发送通知时间（可选）
    last_notified_at = db.Column(db.DateTime, nullable=True)

    # 预留字段：备注、扩展 JSON
    remark = db.Column(db.String(255), nullable=True)
    extra_json = db.Column(db.Text, nullable=True)


class Subscription(db.Model):
    __tablename__ = "subscriptions"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), nullable=False)
    loan_request_id = db.Column(db.Integer, db.ForeignKey("loan_requests.id"), nullable=True)
    created_by_username = db.Column(db.String(100), nullable=True)
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Prepayment(db.Model):
    __tablename__ = "prepayments"

    id = db.Column(db.Integer, primary_key=True)
    loan_request_id = db.Column(db.Integer, db.ForeignKey("loan_requests.id"), nullable=False)

    prepay_date = db.Column(db.Date, nullable=False)
    prepay_amount_fund = db.Column(db.Float, default=0.0)
    prepay_amount_commercial = db.Column(db.Float, default=0.0)

    # reduce_term / reduce_payment
    prepay_type = db.Column(db.String(20), nullable=False)
    created_by_username = db.Column(db.String(100), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class SystemConfig(db.Model):
    __tablename__ = "system_config"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.String(500), nullable=False)
    updated_by_username = db.Column(db.String(100), nullable=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

