"""BR-03 Velocity detection rule.

Aggregates credits over a rolling 30-day window ending on the evaluation date.
Credits above 3x expected monthly turnover score 30; credits above 5x score 50.
Accounts younger than 90 days use Rs 2,00,000 as expected monthly turnover.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from src.common.constants import (
    NEW_ACCOUNT_AGE_DAYS,
    NEW_ACCOUNT_EXPECTED_TURNOVER_PAISE,
    VELOCITY_WINDOW_DAYS,
    RuleCode,
    TransactionType,
)
from src.common.interfaces import AMLReadRepository
from src.common.models import RuleResult
from src.rules.common import make_rule_result, sort_transactions


VELOCITY_3X_SCORE: Decimal = Decimal("30")
VELOCITY_5X_SCORE: Decimal = Decimal("50")
VELOCITY_3X_MULTIPLIER: int = 3
VELOCITY_5X_MULTIPLIER: int = 5


def detect_velocity(
    customer_id: str,
    evaluation_date: date,
    repository: AMLReadRepository,
) -> RuleResult | None:
    """Detect BR-03 velocity for a customer as of ``evaluation_date``."""
    customer = repository.get_customer(customer_id)
    if customer is None:
        return None

    accounts = repository.get_accounts_by_customer(customer_id)
    if not accounts:
        return None

    window_start = evaluation_date - timedelta(days=VELOCITY_WINDOW_DAYS - 1)
    best_score = Decimal("0")
    best_evidence = []
    best_details = ""

    for account in sorted(accounts, key=lambda item: item.account_id):
        transactions = repository.get_transactions_by_account(
            account.account_id,
            start_date=window_start,
            end_date=evaluation_date,
            include_bank_interest=True,
        )
        credits = sort_transactions(
            txn
            for txn in transactions
            if txn.txn_type == TransactionType.CREDIT
            and window_start <= txn.txn_date <= evaluation_date
        )
        if not credits:
            continue

        total_credits_paise = sum(txn.amount_paise for txn in credits)
        expected_turnover_paise = account.expected_monthly_turnover_paise
        if expected_turnover_paise is None:
            expected_turnover_paise = customer.expected_monthly_turnover_paise

        account_age_days = (evaluation_date - account.open_date).days
        if account_age_days < NEW_ACCOUNT_AGE_DAYS:
            expected_turnover_paise = NEW_ACCOUNT_EXPECTED_TURNOVER_PAISE

        if total_credits_paise > VELOCITY_5X_MULTIPLIER * expected_turnover_paise:
            score = VELOCITY_5X_SCORE
        elif total_credits_paise > VELOCITY_3X_MULTIPLIER * expected_turnover_paise:
            score = VELOCITY_3X_SCORE
        else:
            continue

        if score > best_score:
            best_score = score
            best_evidence = list(credits)
            best_details = (
                f"Account {account.account_id}: credits {total_credits_paise} paise "
                f"in {VELOCITY_WINDOW_DAYS}-day window against expected "
                f"{expected_turnover_paise} paise"
            )
        elif score == best_score:
            best_evidence.extend(credits)
            best_details += f"; also account {account.account_id}"

    if best_score <= Decimal("0"):
        return None

    return make_rule_result(
        RuleCode.BR_03,
        best_score,
        evaluation_date,
        best_evidence,
        best_details,
    )
