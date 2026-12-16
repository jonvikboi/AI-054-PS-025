"""Tests for BR-03 velocity detection."""

from datetime import date, datetime

from src.common.constants import TransactionChannel, TransactionType
from src.rules.velocity import detect_velocity
from tests.test_rules.fakes import (
    FakeAMLReadRepository,
    make_account,
    make_customer,
    make_txn,
)


EVAL_DATE = date(2026, 1, 31)


def _repo(expected_paise=50_000_000, open_date=date(2024, 1, 1)):
    repo = FakeAMLReadRepository()
    repo.add_customer(
        make_customer(expected_monthly_turnover_paise=expected_paise)
    )
    repo.add_account(make_account(open_date=open_date))
    return repo


def _add_credit(repo, txn_id, day, amount_paise, month=1):
    repo.add_transaction(
        make_txn(
            txn_id,
            "ACC001",
            datetime(2026, month, day, 10, 0),
            amount_paise,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.NEFT,
        )
    )


def test_velocity_exactly_three_times_expected_does_not_trigger():
    repo = _repo(expected_paise=50_000_000)
    _add_credit(repo, "T1", 5, 150_000_000)
    assert detect_velocity("CUST001", EVAL_DATE, repo) is None


def test_velocity_above_three_times_scores_thirty():
    repo = _repo(expected_paise=50_000_000)
    _add_credit(repo, "T1", 5, 150_000_001)
    result = detect_velocity("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.raw_score == 30
    assert result.evidence_txn_ids == ("T1",)


def test_velocity_above_five_times_scores_fifty():
    repo = _repo(expected_paise=50_000_000)
    _add_credit(repo, "T1", 5, 250_000_001)
    result = detect_velocity("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.raw_score == 50


def test_velocity_exactly_five_times_scores_thirty():
    repo = _repo(expected_paise=50_000_000)
    _add_credit(repo, "T1", 5, 250_000_000)
    result = detect_velocity("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.raw_score == 30


def test_new_account_younger_than_ninety_days_uses_two_lakh_turnover():
    repo = _repo(expected_paise=100_000_000, open_date=date(2026, 1, 1))
    _add_credit(repo, "T1", 5, 60_000_001)
    result = detect_velocity("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.raw_score == 30


def test_account_exactly_ninety_days_old_uses_customer_turnover():
    repo = _repo(expected_paise=100_000_000, open_date=date(2025, 11, 2))
    assert (EVAL_DATE - date(2025, 11, 2)).days == 90
    _add_credit(repo, "T1", 5, 60_000_001)
    assert detect_velocity("CUST001", EVAL_DATE, repo) is None


def test_thirty_day_window_boundary_dates():
    repo = _repo(expected_paise=10_000_000)
    _add_credit(repo, "T_OUT", 1, 30_000_001)
    assert detect_velocity("CUST001", EVAL_DATE, repo) is None

    repo.add_transaction(
        make_txn(
            "T_IN",
            "ACC001",
            datetime(2026, 1, 2, 10, 0),
            30_000_001,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.NEFT,
        )
    )
    result = detect_velocity("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.evidence_txn_ids == ("T_IN",)
