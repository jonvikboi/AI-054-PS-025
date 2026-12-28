"""Shared helpers for AML detection rule modules (BR-02 to BR-07)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Iterable, Sequence

from src.common.constants import RuleCode, TransactionChannel
from src.common.models import RuleResult, Transaction


RULE_CODE_ORDER: dict[RuleCode, int] = {
    RuleCode.BR_02: 0,
    RuleCode.BR_03: 1,
    RuleCode.BR_04: 2,
    RuleCode.BR_05: 3,
    RuleCode.BR_06: 4,
    RuleCode.BR_07: 5,
}


def is_bank_interest(txn: Transaction) -> bool:
    """Return True when a transaction is a bank interest credit (DEC-010)."""
    return bool(txn.is_bank_interest) or txn.channel == TransactionChannel.INTEREST


def chronological_key(txn: Transaction) -> tuple[object, str]:
    """Return the deterministic chronological sort key (txn_timestamp, txn_id)."""
    return (txn.txn_timestamp, txn.txn_id)


def sort_transactions(txns: Iterable[Transaction]) -> list[Transaction]:
    """Return transactions ordered by (txn_timestamp ASC, txn_id ASC)."""
    return sorted(txns, key=chronological_key)


def ordered_unique_txn_ids(txns: Iterable[Transaction]) -> tuple[str, ...]:
    """Return unique transaction IDs in chronological order."""
    seen: set[str] = set()
    ordered: list[str] = []
    for txn in sort_transactions(txns):
        if txn.txn_id not in seen:
            seen.add(txn.txn_id)
            ordered.append(txn.txn_id)
    return tuple(ordered)


def make_rule_result(
    rule_code: RuleCode,
    raw_score: Decimal,
    evaluation_date: date,
    evidence: Sequence[Transaction],
    details: str,
) -> RuleResult:
    """Build a RuleResult with chronologically ordered transaction evidence."""
    return RuleResult(
        rule_code=rule_code,
        raw_score=raw_score,
        evaluated_date=evaluation_date,
        evidence_txn_ids=ordered_unique_txn_ids(evidence),
        details=details,
    )
