"""BR-05 Dormant account activity detection rule.

Detects accounts with no qualifying activity for 12 months that then show
aggregate qualifying activity strictly above Rs 5,00,000 within 30 days.
Bank interest credits are excluded from qualifying activity (DEC-010).
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from decimal import Decimal

from src.common.constants import (
    DORMANCY_INACTIVITY_MONTHS,
    DORMANT_REACTIVATION_THRESHOLD_PAISE,
    DORMANCY_REACTIVATION_WINDOW_DAYS,
    RuleCode,
)
from src.common.interfaces import AMLReadRepository
from src.common.models import RuleResult
from src.rules.common import is_bank_interest, make_rule_result, sort_transactions


DORMANT_ACTIVITY_SCORE: Decimal = Decimal("30")


def add_months(start_date: date, months: int) -> date:
    """Add calendar months to a date, clamping the day to the target month."""
    month_index = start_date.month - 1 + months
    year = start_date.year + month_index // 12
    month = month_index % 12 + 1
    day = min(start_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def detect_dormant_activity(
    customer_id: str,
    evaluation_date: date,
    repository: AMLReadRepository,
) -> RuleResult | None:
    """Detect BR-05 dormant reactivation for a customer as of ``evaluation_date``."""
    accounts = repository.get_accounts_by_customer(customer_id)
    if not accounts:
        return None

    window_start = evaluation_date - timedelta(
        days=DORMANCY_REACTIVATION_WINDOW_DAYS - 1
    )
    triggered_evidence = []
    triggered_accounts: list[str] = []

    for account in sorted(accounts, key=lambda item: item.account_id):
        transactions = repository.get_transactions_by_account(
            account.account_id,
            start_date=window_start,
            end_date=evaluation_date,
            include_bank_interest=True,
        )
        qualifying = sort_transactions(
            txn
            for txn in transactions
            if not is_bank_interest(txn)
            and window_start <= txn.txn_date <= evaluation_date
        )
        if not qualifying:
            continue

        total_activity_paise = sum(txn.amount_paise for txn in qualifying)
        if total_activity_paise <= DORMANT_REACTIVATION_THRESHOLD_PAISE:
            continue

        first_activity = qualifying[0]
        last_prior = repository.get_last_qualifying_transaction_before(
            account.account_id,
            first_activity.txn_date,
        )
        if last_prior is not None:
            reference_date = last_prior.txn_date
        else:
            reference_date = account.open_date

        dormant_until = add_months(reference_date, DORMANCY_INACTIVITY_MONTHS)
        if first_activity.txn_date < dormant_until:
            continue

        triggered_accounts.append(account.account_id)
        triggered_evidence.extend(qualifying)

    if not triggered_evidence:
        return None

    details = (
        f"Dormant reactivation on account(s) {', '.join(triggered_accounts)}: "
        f"qualifying activity in {DORMANCY_REACTIVATION_WINDOW_DAYS}-day window "
        f"exceeds {DORMANT_REACTIVATION_THRESHOLD_PAISE} paise after "
        f"{DORMANCY_INACTIVITY_MONTHS} months of inactivity"
    )
    return make_rule_result(
        RuleCode.BR_05,
        DORMANT_ACTIVITY_SCORE,
        evaluation_date,
        triggered_evidence,
        details,
    )
