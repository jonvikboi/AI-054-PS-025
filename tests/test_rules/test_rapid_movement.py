"""Tests for BR-04 rapid movement detection."""

from datetime import date, datetime

from src.common.constants import TransactionChannel, TransactionType
from src.rules.rapid_movement import detect_rapid_movement
from tests.test_rules.fakes import (
    FakeAMLReadRepository,
    make_account,
    make_customer,
    make_txn,
)


EVAL_DATE = date(2026, 1, 31)
CREDIT_TS = datetime(2026, 1, 10, 10, 0)
CREDIT_AMOUNT = 50_000_000  # Rs 5,00,000


def _repo():
    repo = FakeAMLReadRepository()
    repo.add_customer(make_customer())
    repo.add_account(make_account())
    return repo


def _add_credit(repo, amount_paise=CREDIT_AMOUNT, counterparty_id=None):
    repo.add_transaction(
        make_txn(
            "T_CREDIT",
            "ACC001",
            CREDIT_TS,
            amount_paise,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.NEFT,
            counterparty_id=counterparty_id,
        )
    )


def _add_debit(repo, timestamp, amount_paise, counterparty_id=None):
    repo.add_transaction(
        make_txn(
            "T_DEBIT",
            "ACC001",
            timestamp,
            amount_paise,
            txn_type=TransactionType.DEBIT,
            channel=TransactionChannel.NEFT,
            counterparty_id=counterparty_id,
        )
    )


def test_outward_transfer_exactly_48_hours_after_credit_triggers():
    repo = _repo()
    _add_credit(repo)
    _add_debit(repo, datetime(2026, 1, 12, 10, 0), 40_000_000)
    result = detect_rapid_movement("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.raw_score == 35
    assert result.evidence_txn_ids == ("T_CREDIT", "T_DEBIT")


def test_outward_transfer_after_48_hours_does_not_trigger():
    repo = _repo()
    _add_credit(repo)
    _add_debit(repo, datetime(2026, 1, 12, 10, 0, 1), 40_000_000)
    assert detect_rapid_movement("CUST001", EVAL_DATE, repo) is None


def test_below_eighty_percent_does_not_trigger():
    repo = _repo()
    _add_credit(repo)
    _add_debit(repo, datetime(2026, 1, 11, 10, 0), 39_999_999)
    assert detect_rapid_movement("CUST001", EVAL_DATE, repo) is None


def test_exactly_eighty_percent_triggers():
    repo = _repo()
    _add_credit(repo)
    _add_debit(repo, datetime(2026, 1, 11, 10, 0), 40_000_000)
    assert detect_rapid_movement("CUST001", EVAL_DATE, repo) is not None


def test_matching_counterparties_add_twenty_five():
    repo = _repo()
    _add_credit(repo, counterparty_id="CP-001")
    _add_debit(
        repo,
        datetime(2026, 1, 11, 10, 0),
        40_000_000,
        counterparty_id="CP-001",
    )
    result = detect_rapid_movement("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.raw_score == 60


def test_credit_exactly_two_lakh_is_not_qualifying():
    repo = _repo()
    _add_credit(repo, amount_paise=20_000_000)
    _add_debit(repo, datetime(2026, 1, 11, 10, 0), 20_000_000)
    assert detect_rapid_movement("CUST001", EVAL_DATE, repo) is None

def test_outward_transfer_after_evaluation_date_is_not_counted():
    """Future-dated outflows must not affect an evaluation as of that date."""
    repo = _repo()
    _add_credit(repo)
    _add_debit(repo, datetime(2026, 1, 11, 9, 0), 40_000_000)

    result = detect_rapid_movement("CUST001", date(2026, 1, 10), repo)

    assert result is None

