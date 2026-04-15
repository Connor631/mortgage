from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import List, Literal, Dict, Any, Tuple


RepaymentType = Literal["equal_payment", "equal_principal"]


@dataclass
class PeriodDetail:
    period_index: int
    due_date: date
    principal: float
    interest: float
    remaining_principal: float


def _add_months(base: date, months: int, target_day: int) -> date:
    year = base.year + (base.month - 1 + months) // 12
    month = (base.month - 1 + months) % 12 + 1
    day = min(target_day, 28)
    # 简化处理：统一限制到 28 号，避免大小月差异问题
    return date(year, month, day)


def _first_due_date(disbursement_date: date, monthly_due_day: int) -> date:
    """根据放款日与每月还款日，计算首次还款日（不早于放款日）。"""
    target_day = min(max(monthly_due_day, 1), 28)

    # 如果放款日当月还没过还款日，则首期就在当月；否则顺延到下月
    # 注意：若放款日/计息起点恰好等于还款日，通常首期应为下一个还款日
    if disbursement_date.day < target_day:
        return date(disbursement_date.year, disbursement_date.month, target_day)

    # 顺延到下一个月
    year = disbursement_date.year + (disbursement_date.month // 12)
    month = 1 if disbursement_date.month == 12 else disbursement_date.month + 1
    return date(year, month, target_day)


def _calc_single_loan(
    principal: float,
    annual_rate: float,
    years: int,
    start_date: date,
    monthly_due_day: int,
    repayment_type: RepaymentType,
) -> List[PeriodDetail]:
    months = years * 12
    return _calc_single_loan_by_months(
        principal=principal,
        annual_rate=annual_rate,
        months=months,
        start_date=start_date,
        monthly_due_day=monthly_due_day,
        repayment_type=repayment_type,
    )


def _calc_single_loan_by_months(
    principal: float,
    annual_rate: float,
    months: int,
    start_date: date,
    monthly_due_day: int,
    repayment_type: RepaymentType,
) -> List[PeriodDetail]:
    if months <= 0 or principal <= 0:
        return []

    monthly_rate = annual_rate / 12 / 100.0
    # 日利率按 360 天计
    daily_rate = annual_rate / 360 / 100.0
    schedule: List[PeriodDetail] = []

    target_day = min(max(monthly_due_day, 1), 28)
    first_due = _first_due_date(start_date, monthly_due_day)

    if repayment_type == "equal_payment":
        if monthly_rate == 0:
            monthly_payment = principal / months
        else:
            monthly_payment = principal * monthly_rate * (1 + monthly_rate) ** months / ((1 + monthly_rate) ** months - 1)

        remaining = principal
        for i in range(1, months + 1):
            if i == 1:
                due = first_due
                if start_date.day == target_day:
                    # 从上一个还款日开始的新一期：按整月计息
                    interest = remaining * monthly_rate
                else:
                    days = max((due - start_date).days, 0)
                    interest = remaining * daily_rate * days
            else:
                due = _add_months(first_due, i - 1, monthly_due_day)
                interest = remaining * monthly_rate

            principal_part = monthly_payment - interest
            remaining -= principal_part
            if remaining < 0:
                principal_part += remaining
                remaining = 0.0
            schedule.append(
                PeriodDetail(
                    period_index=i,
                    due_date=due,
                    principal=round(principal_part, 2),
                    interest=round(interest, 2),
                    remaining_principal=round(remaining, 2),
                )
            )
    else:  # equal_principal
        principal_part = principal / months
        remaining = principal
        for i in range(1, months + 1):
            if i == 1:
                due = first_due
                if start_date.day == target_day:
                    # 从上一个还款日开始的新一期：按整月计息
                    interest = remaining * monthly_rate
                else:
                    days = max((due - start_date).days, 0)
                    interest = remaining * daily_rate * days
            else:
                due = _add_months(first_due, i - 1, monthly_due_day)
                interest = remaining * monthly_rate

            payment_principal = principal_part
            remaining -= payment_principal
            if remaining < 0:
                payment_principal += remaining
                remaining = 0.0
            schedule.append(
                PeriodDetail(
                    period_index=i,
                    due_date=due,
                    principal=round(payment_principal, 2),
                    interest=round(interest, 2),
                    remaining_principal=round(remaining, 2),
                )
            )

    return schedule


def calculate_combined_plan(
    *,
    loan_type: str,
    commercial_principal: float,
    commercial_annual_rate: float,
    commercial_years: int | None,
    fund_principal: float,
    fund_annual_rate: float,
    fund_years: int | None,
    start_date: date,
    monthly_due_day: int,
    repayment_type: RepaymentType,
) -> Dict[str, Any]:
    """根据贷款类型计算整体还款计划，返回通用结构。"""
    commercial_schedule, fund_schedule = _build_component_schedules(
        loan_type=loan_type,
        commercial_principal=commercial_principal,
        commercial_annual_rate=commercial_annual_rate,
        commercial_years=commercial_years,
        fund_principal=fund_principal,
        fund_annual_rate=fund_annual_rate,
        fund_years=fund_years,
        start_date=start_date,
        monthly_due_day=monthly_due_day,
        repayment_type=repayment_type,
    )
    return _aggregate_schedules(start_date, commercial_schedule, fund_schedule)


def _build_component_schedules(
    *,
    loan_type: str,
    commercial_principal: float,
    commercial_annual_rate: float,
    commercial_years: int | None,
    fund_principal: float,
    fund_annual_rate: float,
    fund_years: int | None,
    start_date: date,
    monthly_due_day: int,
    repayment_type: RepaymentType,
) -> Tuple[List[PeriodDetail], List[PeriodDetail]]:
    """返回商贷、公积金各自的还款计划明细（未聚合）。"""
    if loan_type == "commercial":
        c_years = commercial_years or 0
        commercial_schedule = _calc_single_loan(
            commercial_principal,
            commercial_annual_rate,
            c_years,
            start_date,
            monthly_due_day,
            repayment_type,
        )
        fund_schedule: List[PeriodDetail] = []
    elif loan_type == "fund":
        f_years = fund_years or 0
        fund_schedule = _calc_single_loan(
            fund_principal,
            fund_annual_rate,
            f_years,
            start_date,
            monthly_due_day,
            repayment_type,
        )
        commercial_schedule = []
    else:  # combined
        c_years = commercial_years or 0
        f_years = fund_years or 0
        commercial_schedule = _calc_single_loan(
            commercial_principal,
            commercial_annual_rate,
            c_years,
            start_date,
            monthly_due_day,
            repayment_type,
        )
        fund_schedule = _calc_single_loan(
            fund_principal,
            fund_annual_rate,
            f_years,
            start_date,
            monthly_due_day,
            repayment_type,
        )

    return commercial_schedule, fund_schedule


def _aggregate_schedules(
    start_date: date,
    commercial_schedule: List[PeriodDetail],
    fund_schedule: List[PeriodDetail],
) -> Dict[str, Any]:
    # 说明：由于提前还款会在某一部分（商贷/公积金）插入额外记录，
    # 两个计划不能再按 index/期数直接对齐。这里改为按日期时间线进行合并：
    # - 某日期只有一侧有记录时，另一侧本金/利息为 0，剩余本金沿用上一期余额
    combined_rows: List[Dict[str, Any]] = []

    def _initial_remaining(schedule: List[PeriodDetail]) -> float:
        if not schedule:
            return 0.0
        first = schedule[0]
        return float(first.remaining_principal + first.principal)

    i = 0
    j = 0
    last_remaining_commercial = _initial_remaining(commercial_schedule)
    last_remaining_fund = _initial_remaining(fund_schedule)

    total_interest = 0.0
    total_payment = 0.0

    while i < len(commercial_schedule) or j < len(fund_schedule):
        c_next = commercial_schedule[i] if i < len(commercial_schedule) else None
        f_next = fund_schedule[j] if j < len(fund_schedule) else None

        if c_next is not None and (f_next is None or c_next.due_date < f_next.due_date):
            due_date = c_next.due_date
            c = c_next
            f = None
            i += 1
        elif f_next is not None and (c_next is None or f_next.due_date < c_next.due_date):
            due_date = f_next.due_date
            f = f_next
            c = None
            j += 1
        else:
            # 相同日期：同一行合并展示
            due_date = c_next.due_date if c_next else (f_next.due_date if f_next else start_date)
            c = c_next
            f = f_next
            if c_next is not None:
                i += 1
            if f_next is not None:
                j += 1

        fund_principal_part = float(f.principal) if f else 0.0
        fund_interest_part = float(f.interest) if f else 0.0
        if f:
            last_remaining_fund = float(f.remaining_principal)
        remaining_fund = last_remaining_fund

        commercial_principal_part = float(c.principal) if c else 0.0
        commercial_interest_part = float(c.interest) if c else 0.0
        if c:
            last_remaining_commercial = float(c.remaining_principal)
        remaining_commercial = last_remaining_commercial

        total_p = fund_principal_part + fund_interest_part + commercial_principal_part + commercial_interest_part
        total_principal = fund_principal_part + commercial_principal_part
        total_int = fund_interest_part + commercial_interest_part

        total_interest += total_int
        total_payment += total_p

        combined_rows.append(
            {
                "period_index": len(combined_rows) + 1,
                "due_date": due_date,
                "fund_principal_part": round(fund_principal_part, 2),
                "fund_interest_part": round(fund_interest_part, 2),
                "remaining_fund_principal": round(remaining_fund, 2),
                "commercial_principal_part": round(commercial_principal_part, 2),
                "commercial_interest_part": round(commercial_interest_part, 2),
                "remaining_commercial_principal": round(remaining_commercial, 2),
                "total_principal": round(total_principal, 2),
                "total_interest": round(total_int, 2),
                "total_payment": round(total_p, 2),
            }
        )

    summary = {
        "total_interest": round(total_interest, 2),
        "total_payment": round(total_payment, 2),
    }

    return {"schedule": combined_rows, "summary": summary}


def _apply_prepayment_to_single_schedule(
    schedule: List[PeriodDetail],
    *,
    annual_rate: float,
    disbursement_date: date,
    prepay_date: date,
    prepay_amount: float,
    prepay_type: str,
    prepay_new_years: int | None,
    monthly_due_day: int,
    repayment_type: RepaymentType,
) -> List[PeriodDetail]:
    """在单一贷款计划上应用提前还款，并生成新的完整计划。"""
    if not schedule or prepay_amount <= 0 or annual_rate <= 0:
        return schedule

    # 若提前还款发生在第一期还款日前，则“上个还款日”视为放款日
    if prepay_date < schedule[0].due_date:
        last_idx = -1
        last_due_date = disbursement_date
        # 贷款尚未开始还款，剩余本金为原始本金
        original_principal = float(schedule[0].remaining_principal + schedule[0].principal)
        remaining_before_prepay = original_principal
        last_period_index = 0
    else:
        # 找到提前还款前最近一期
        past_indices = [i for i, p in enumerate(schedule) if p.due_date <= prepay_date]
        last_idx = past_indices[-1] if past_indices else 0
        last_period = schedule[last_idx]
        last_due_date = last_period.due_date
        remaining_before_prepay = float(last_period.remaining_principal)
        last_period_index = int(last_period.period_index)

    # 计算从上期还款日至提前还款日之间的日息（360 天计）
    days = max((prepay_date - last_due_date).days, 0)
    daily_rate = annual_rate / 360 / 100.0
    interest_extra = prepay_amount * daily_rate * days if days > 0 else 0.0

    remaining_after_prepay = max(remaining_before_prepay - prepay_amount, 0.0)

    prepay_row = PeriodDetail(
        period_index=last_period_index + 1,
        due_date=prepay_date,
        principal=round(prepay_amount, 2),
        interest=round(interest_extra, 2),
        remaining_principal=round(remaining_after_prepay, 2),
    )

    # 之后的还款计划
    total_months = len(schedule)
    months_before = last_idx + 1  # 截止到 last_period 为止的期数；若 last_idx=-1，则为 0

    if remaining_after_prepay <= 0:
        # 提前一次性还清
        new_schedule_tail: List[PeriodDetail] = []
    else:
        if prepay_type == "reduce_term" and prepay_new_years:
            tail_months = prepay_new_years * 12
        else:
            # 期限不变，减少月供：保持总期数不变
            tail_months = max(total_months - months_before, 0)

        new_schedule_tail = _calc_single_loan_by_months(
            principal=remaining_after_prepay,
            annual_rate=annual_rate,
            months=tail_months,
            start_date=last_due_date,
            monthly_due_day=monthly_due_day,
            repayment_type=repayment_type,
        )

        # 期数连续
        for i, p in enumerate(new_schedule_tail, start=1):
            new_schedule_tail[i - 1] = PeriodDetail(
                period_index=prepay_row.period_index + i,
                due_date=p.due_date,
                principal=p.principal,
                interest=p.interest,
                remaining_principal=p.remaining_principal,
            )

    # 保留提前还款前的原计划（包含 last_period），再接上提前还款行及之后的新计划
    head = schedule[: last_idx + 1] if last_idx >= 0 else []
    return head + [prepay_row] + new_schedule_tail


def calculate_combined_plan_with_prepayment(
    *,
    loan_type: str,
    commercial_principal: float,
    commercial_annual_rate: float,
    commercial_years: int | None,
    fund_principal: float,
    fund_annual_rate: float,
    fund_years: int | None,
    start_date: date,
    monthly_due_day: int,
    repayment_type: RepaymentType,
    prepay_date: date,
    prepay_amount_fund: float,
    prepay_amount_commercial: float,
    prepay_type: str,
    prepay_new_years: int | None,
) -> Dict[str, Any]:
    """带提前还款的整体还款计划。"""
    commercial_schedule, fund_schedule = _build_component_schedules(
        loan_type=loan_type,
        commercial_principal=commercial_principal,
        commercial_annual_rate=commercial_annual_rate,
        commercial_years=commercial_years,
        fund_principal=fund_principal,
        fund_annual_rate=fund_annual_rate,
        fund_years=fund_years,
        start_date=start_date,
        monthly_due_day=monthly_due_day,
        repayment_type=repayment_type,
    )

    # 在各自计划中应用提前还款
    if prepay_amount_commercial > 0:
        commercial_schedule = _apply_prepayment_to_single_schedule(
            commercial_schedule,
            annual_rate=commercial_annual_rate,
            disbursement_date=start_date,
            prepay_date=prepay_date,
            prepay_amount=prepay_amount_commercial,
            prepay_type=prepay_type,
            prepay_new_years=prepay_new_years,
            monthly_due_day=monthly_due_day,
            repayment_type=repayment_type,
        )
    if prepay_amount_fund > 0:
        fund_schedule = _apply_prepayment_to_single_schedule(
            fund_schedule,
            annual_rate=fund_annual_rate,
            disbursement_date=start_date,
            prepay_date=prepay_date,
            prepay_amount=prepay_amount_fund,
            prepay_type=prepay_type,
            prepay_new_years=prepay_new_years,
            monthly_due_day=monthly_due_day,
            repayment_type=repayment_type,
        )

    # 重新聚合
    return _aggregate_schedules(start_date, commercial_schedule, fund_schedule)


def calc_year_stats(schedule_rows: List[Dict[str, Any]], current_date: date) -> Dict[str, float]:
    """统计当年已还与待还金额（基于合计金额）。"""
    year = current_date.year
    paid = 0.0
    remaining = 0.0

    for row in schedule_rows:
        due: date = row["due_date"]
        if due.year != year:
            continue
        amount = float(row["total_payment"])
        if due <= current_date:
            paid += amount
        else:
            remaining += amount

    return {
        "year_paid_amount": round(paid, 2),
        "year_remaining_amount": round(remaining, 2),
    }

