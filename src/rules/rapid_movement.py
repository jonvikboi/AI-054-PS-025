"""BR-04 Rapid movement detection rule.

Detects credits strictly above Rs 2,00,000 where at least 80% of the credit is
transferred out from the same account within 48 hours (inclusive boundary).
The base score is 35, with a +25 bonus when an outward transfer counterparty
matches the inward counterparty.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from src.common.constants import (
    RAPID_MOVEMENT_MIN_CREDIT_PAISE,
    RAPID_MOVEMENT_OUTFLOW_RATIO,
    RAPID_MOVEMENT_WINDOW_HOURS,
    RuleCode,
    TransactionType,
)
from src.common.interfaces import AMLReadRepository
from src.common.models import RuleResult, Transaction
from src.rules.common import make_rule_result, sort_transactions


RAPID_MOVEMENT_BASE_SCORE: Decimal = Decimal("35")
RAPID_MOVEMENT_COUNTERPARTY_BONUS: Decimal = Decimal("25")


def _counterparties_match(inward: Transaction, outward: Transaction) -> bool:
    """Return True when inward and outward counterparties match."""
    inward_id = (inward.counterparty_id or "").strip()
    outward_id = (outward.counterparty_id or "").strip()
    if inward_id and outward_id:
        return inward_id == outward_id

    inward_name = (inward.counterparty_name or "").strip().casefold()
    outward_name = (outward.counterparty_name or "").strip().casefold()
    return bool(inward_name and outward_name and inward_name == outward_name)


def detect_rapid_movement(
    customer_id: str,
    evaluation_date: date,
    repository: AMLReadRepository,
) -> RuleResult | None:
    """Detect BR-04 rapid movement for a customer as of ``evaluation_date``."""
    transactions = repository.get_transactions_by_customer(
        customer_id,
        start_date=None,
        end_date=evaluation_date,
        include_bank_interest=True,
    )
    credits = sort_transactions(
        txn
        for txn in transactions
        if txn.txn_type == TransactionType.CREDIT
        and txn.txn_date <= evaluation_date
        and txn.amount_paise > RAPID_MOVEMENT_MIN_CREDIT_PAISE
    )
    if not credits:
        return None

    best_score = Decimal("0")
    best_evidence: list[Transaction] = []
    best_details = ""
    window_delta = timedelta(hours=RAPID_MOVEMENT_WINDOW_HOURS)

    for credit in credits:
        window_end = credit.txn_timestamp + window_delta
        window_transactions = repository.get_transactions_by_timestamp_window(
            credit.account_id,
            credit.txn_timestamp,
            window_end,
            include_bank_interest=True,
        )
        outward_debits = sort_transactions(
            txn
            for txn in window_transactions
            if txn.txn_type == TransactionType.DEBIT
            and txn.account_id == credit.account_id
            and txn.txn_date <= evaluation_date
            and credit.txn_timestamp <= txn.txn_timestamp <= window_end
        )
        if not outward_debits:
            continue

        total_out_paise = sum(txn.amount_paise for txn in outward_debits)
        threshold_paise = (
            Decimal(credit.amount_paise) * RAPID_MOVEMENT_OUTFLOW_RATIO
        )
        if Decimal(total_out_paise) < threshold_paise:
            continue

        counterparty_match = any(
            _counterparties_match(credit, debit) for debit in outward_debits
        )
        score = RAPID_MOVEMENT_BASE_SCORE
        if counterparty_match:
            score += RAPID_MOVEMENT_COUNTERPARTY_BONUS

        evidence = [credit, *outward_debits]
        if score > best_score:
            best_score = score
            best_evidence = list(evidence)
            best_details = (
                f"Credit {credit.txn_id} moved out {total_out_paise} paise within "
                f"{RAPID_MOVEMENT_WINDOW_HOURS} hours; counterparty match="
                f"{counterparty_match}"
            )
        elif score == best_score:
            best_evidence.extend(evidence)

    if best_score <= Decimal("0"):
        return None

    return make_rule_result(
        RuleCode.BR_04,
        best_score,
        evaluation_date,
        best_evidence,
        best_details,
    )
