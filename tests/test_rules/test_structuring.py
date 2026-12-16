"""Tests for BR-02 structuring detection."""

from datetime import date, datetime

from src.common.constants import RuleCode, TransactionChannel, TransactionType
from src.rules.structuring import detect_structuring
from tests.test_rules.fakes import (
    FakeAMLReadRepository,
    make_account,
    make_customer,
    make_txn,
)


EVAL_DATE = date(2026, 1, 31)


def _repo_with_deposits(deposits):
    repo = FakeAMLReadRepository()
    repo.add_customer(make_customer())
    repo.add_account(make_account())
    for index, spec in enumerate(deposits, start=1):
        day, amount, branch = spec[:3]
        channel = spec[3] if len(spec) > 3 else TransactionChannel.CASH
        txn_type = spec[4] if len(spec) > 4 else TransactionType.CREDIT
        repo.add_transaction(
            make_txn(
                f"T{index}",
                "ACC001",
                datetime(2026, 1, day, 10, 0),
                amount,
                txn_type=txn_type,
                channel=channel,
                branch_code=branch,
            )
        )
    return repo


def test_exactly_nine_lakh_deposit_is_inclusive():
    repo = _repo_with_deposits(
        [
            (1, 90_000_000, "BR001"),
            (2, 90_000_000, "BR001"),
            (3, 90_000_000, "BR001"),
        ]
    )
    result = detect_structuring("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.rule_code == RuleCode.BR_02
    assert result.raw_score == 40


def test_exactly_ten_lakh_transaction_is_not_qualifying():
    repo = _repo_with_deposits(
        [
            (1, 100_000_000, "BR001"),
            (2, 95_000_000, "BR001"),
            (3, 95_000_000, "BR001"),
        ]
    )
    assert detect_structuring("CUST001", EVAL_DATE, repo) is None


def test_maximum_structuring_amount_is_inclusive():
    repo = _repo_with_deposits(
        [
            (1, 99_999_900, "BR001"),
            (2, 95_000_000, "BR001"),
            (3, 95_000_000, "BR001"),
        ]
    )
    assert detect_structuring("CUST001", EVAL_DATE, repo) is not None


def test_three_deposits_inside_seven_calendar_days():
    repo = _repo_with_deposits(
        [
            (1, 95_000_000, "BR001"),
            (3, 95_000_000, "BR001"),
            (7, 95_000_000, "BR001"),
        ]
    )
    result = detect_structuring("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.raw_score == 40
    assert result.evidence_txn_ids == ("T1", "T2", "T3")


def test_deposits_across_multiple_branches_add_twenty():
    repo = _repo_with_deposits(
        [
            (1, 95_000_000, "BR001"),
            (2, 95_000_000, "BR002"),
            (3, 95_000_000, "BR001"),
        ]
    )
    result = detect_structuring("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.raw_score == 60


def test_third_deposit_outside_window_does_not_trigger():
    repo = _repo_with_deposits(
        [
            (1, 95_000_000, "BR001"),
            (4, 95_000_000, "BR001"),
            (8, 95_000_000, "BR001"),
        ]
    )
    assert detect_structuring("CUST001", EVAL_DATE, repo) is None


def test_non_cash_or_debit_deposits_are_ignored():
    repo = _repo_with_deposits(
        [
            (1, 95_000_000, "BR001", TransactionChannel.NEFT),
            (2, 95_000_000, "BR001", TransactionChannel.CASH, TransactionType.DEBIT),
            (3, 95_000_000, "BR001"),
        ]
    )
    assert detect_structuring("CUST001", EVAL_DATE, repo) is None
