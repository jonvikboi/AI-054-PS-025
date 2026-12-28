"""BR-02 Structuring detection rule.

Detects three or more qualifying cash deposits inside a rolling seven-day
window. Each deposit must be between Rs 9,00,000 and Rs 9,99,999 inclusive.
The base score is 40, with a +20 bonus when deposits touch two or more branches.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.common.constants import (
    STRUCTURING_MAX_PAISE,
    STRUCTURING_MIN_DEPOSIT_COUNT,
    STRUCTURING_MIN_PAISE,
    STRUCTURING_MULTI_BRANCH_MIN,
    STRUCTURING_WINDOW_DAYS,
    RuleCode,
    TransactionChannel,
    TransactionType,
)
from src.common.interfaces import AMLReadRepository
from src.common.models import RuleResult
from src.rules.common import chronological_key, make_rule_result


STRUCTURING_BASE_SCORE: Decimal = Decimal("40")
STRUCTURING_MULTI_BRANCH_BONUS: Decimal = Decimal("20")


def _is_qualifying_deposit(txn) -> bool:
    return (
        txn.txn_type == TransactionType.CREDIT
        and txn.channel == TransactionChannel.CASH
        and STRUCTURING_MIN_PAISE <= txn.amount_paise <= STRUCTURING_MAX_PAISE
    )


def detect_structuring(
    customer_id: str,
    evaluation_date: date,
    repository: AMLReadRepository,
) -> RuleResult | None:
    """Detect BR-02 structuring for a customer as of ``evaluation_date``.

    DEC-008 interpretation used here: a rolling seven-day window covers seven
    inclusive calendar days, so the difference between the first and last
    deposit dates must be at most six days.
    """
    transactions = repository.get_transactions_by_customer(
        customer_id,
        start_date=None,
        end_date=evaluation_date,
        include_bank_interest=True,
    )
    deposits = [
        txn
        for txn in transactions
        if txn.txn_date <= evaluation_date and _is_qualifying_deposit(txn)
    ]
    deposits.sort(key=chronological_key)

    if len(deposits) < STRUCTURING_MIN_DEPOSIT_COUNT:
        return None

    marked_indices: set[int] = set()
    left = 0
    max_date_span_days = STRUCTURING_WINDOW_DAYS - 1
    for right, deposit in enumerate(deposits):
        while (deposit.txn_date - deposits[left].txn_date).days > max_date_span_days:
            left += 1
        if right - left + 1 >= STRUCTURING_MIN_DEPOSIT_COUNT:
            marked_indices.update(range(left, right + 1))

    if not marked_indices:
        return None

    evidence = [deposits[index] for index in sorted(marked_indices)]
    accounts = {
        account.account_id: account
        for account in repository.get_accounts_by_customer(customer_id)
    }

    branches: set[str] = set()
    for txn in evidence:
        branch = txn.branch_code
        if (not branch or not branch.strip()) and txn.account_id in accounts:
            branch = accounts[txn.account_id].branch_code
        if branch and branch.strip():
            branches.add(branch.strip())

    multi_branch = len(branches) >= STRUCTURING_MULTI_BRANCH_MIN
    raw_score = STRUCTURING_BASE_SCORE
    if multi_branch:
        raw_score += STRUCTURING_MULTI_BRANCH_BONUS

    details = (
        f"{len(evidence)} qualifying cash deposits within a rolling "
        f"{STRUCTURING_WINDOW_DAYS}-day window; {len(branches)} branch(es)"
    )
    return make_rule_result(
        RuleCode.BR_02,
        raw_score,
        evaluation_date,
        evidence,
        details,
    )
