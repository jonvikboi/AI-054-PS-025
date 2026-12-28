"""Tests for BR-05 dormant account activity detection."""

from datetime import date, datetime

from src.common.constants import TransactionChannel, TransactionType
from src.rules.dormant_activity import detect_dormant_activity
from tests.test_rules.fakes import (
    FakeAMLReadRepository,
    make_account,
    make_customer,
    make_txn,
)


EVAL_DATE = date(2026, 1, 31)


def _repo(open_date=date(2020, 1, 1)):
    repo = FakeAMLReadRepository()
    repo.add_customer(make_customer())
    repo.add_account(make_account(open_date=open_date))
    return repo


def _add_non_interest(repo, txn_id, when, amount_paise):
    repo.add_transaction(
        make_txn(
            txn_id,
            "ACC001",
            when,
            amount_paise,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.NEFT,
        )
    )


def _add_interest(repo, txn_id, when, amount_paise):
    repo.add_transaction(
        make_txn(
            txn_id,
            "ACC001",
            when,
            amount_paise,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.INTEREST,
            is_bank_interest=True,
        )
    )


def test_dormant_account_reactivation_above_five_lakh_scores_thirty():
    repo = _repo()
    _add_non_interest(repo, "T_OLD", datetime(2024, 6, 1, 10, 0), 1_000)
    _add_non_interest(repo, "T_NEW", datetime(2026, 1, 10, 10, 0), 50_000_001)
    result = detect_dormant_activity("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.raw_score == 30
    assert result.evidence_txn_ids == ("T_NEW",)


def test_recent_normal_activity_prevents_dormancy_alert():
    repo = _repo()
    _add_non_interest(repo, "T_OLD", datetime(2025, 8, 1, 10, 0), 1_000)
    _add_non_interest(repo, "T_NEW", datetime(2026, 1, 10, 10, 0), 50_000_001)
    assert detect_dormant_activity("CUST001", EVAL_DATE, repo) is None


def test_only_interest_credits_do_not_reactivate_dormancy():
    repo = _repo()
    _add_non_interest(repo, "T_OLD", datetime(2024, 1, 1, 10, 0), 1_000)
    _add_interest(repo, "T_INT1", datetime(2025, 6, 1, 10, 0), 10_000_000)
    _add_interest(repo, "T_INT2", datetime(2025, 12, 1, 10, 0), 10_000_000)
    assert detect_dormant_activity("CUST001", EVAL_DATE, repo) is None


def test_interest_credits_during_dormancy_are_ignored_when_real_activity_occurs():
    repo = _repo()
    _add_non_interest(repo, "T_OLD", datetime(2024, 1, 1, 10, 0), 1_000)
    _add_interest(repo, "T_INT", datetime(2025, 12, 1, 10, 0), 10_000_000)
    _add_non_interest(repo, "T_NEW", datetime(2026, 1, 10, 10, 0), 50_000_001)
    result = detect_dormant_activity("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.evidence_txn_ids == ("T_NEW",)


def test_activity_exactly_five_lakh_does_not_trigger():
    repo = _repo()
    _add_non_interest(repo, "T_OLD", datetime(2024, 1, 1, 10, 0), 1_000)
    _add_non_interest(repo, "T_NEW", datetime(2026, 1, 10, 10, 0), 50_000_000)
    assert detect_dormant_activity("CUST001", EVAL_DATE, repo) is None


def test_exact_twelve_month_gap_counts_as_dormant():
    repo = _repo()
    _add_non_interest(repo, "T_OLD", datetime(2025, 1, 10, 10, 0), 1_000)
    _add_non_interest(repo, "T_NEW", datetime(2026, 1, 10, 10, 0), 50_000_001)
    assert detect_dormant_activity("CUST001", EVAL_DATE, repo) is not None
