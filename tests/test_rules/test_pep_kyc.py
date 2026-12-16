"""Tests for BR-06 PEP and BR-07 KYC expiry rules and adders."""

from datetime import date, datetime
from decimal import Decimal

from src.common.constants import TransactionChannel, TransactionType
from src.rules.kyc_expiry import detect_expired_kyc
from src.rules.pep import detect_pep
from src.scoring.risk import (
    calculate_kyc_adder,
    calculate_pep_adder,
)
from tests.test_rules.fakes import (
    FakeAMLReadRepository,
    make_account,
    make_customer,
    make_txn,
)


EVAL_DATE = date(2026, 1, 31)


def _repo(customer):
    repo = FakeAMLReadRepository()
    repo.add_customer(customer)
    repo.add_account(make_account())
    return repo


def _add_credit(repo, txn_id, when, amount_paise):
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


def test_pep_single_transaction_above_five_lakh_triggers_rule():
    repo = _repo(make_customer(is_pep=True))
    _add_credit(repo, "T1", datetime(2026, 1, 10, 10, 0), 50_000_001)
    result = detect_pep("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.raw_score == 20
    assert result.evidence_txn_ids == ("T1",)


def test_pep_single_transaction_exactly_five_lakh_does_not_trigger():
    repo = _repo(make_customer(is_pep=True))
    _add_credit(repo, "T1", datetime(2026, 1, 10, 10, 0), 50_000_000)
    assert detect_pep("CUST001", EVAL_DATE, repo) is None


def test_pep_family_member_flag_gets_pep_treatment():
    repo = _repo(make_customer(is_pep_family=True))
    _add_credit(repo, "T1", datetime(2026, 1, 10, 10, 0), 50_000_001)
    result = detect_pep("CUST001", EVAL_DATE, repo)
    assert result is not None


def test_related_pep_customer_id_gets_pep_treatment():
    repo = _repo(make_customer(related_pep_customer_id="CUST_PEP"))
    _add_credit(repo, "T1", datetime(2026, 1, 10, 10, 0), 50_000_001)
    result = detect_pep("CUST001", EVAL_DATE, repo)
    assert result is not None


def test_non_pep_customer_does_not_trigger_pep_rule():
    repo = _repo(make_customer())
    _add_credit(repo, "T1", datetime(2026, 1, 10, 10, 0), 50_000_001)
    assert detect_pep("CUST001", EVAL_DATE, repo) is None


def test_pep_adder_for_pep_and_non_pep_customers():
    assert calculate_pep_adder(make_customer(is_pep=True)) == Decimal("20")
    assert calculate_pep_adder(make_customer(is_pep_family=True)) == Decimal("20")
    assert calculate_pep_adder(make_customer()) == Decimal("0")


def test_kyc_expiry_on_transaction_date_is_still_valid():
    customer = make_customer(kyc_expiry_date=date(2026, 1, 10))
    repo = _repo(customer)
    _add_credit(repo, "T1", datetime(2026, 1, 10, 10, 0), 10_000_001)
    assert detect_expired_kyc("CUST001", EVAL_DATE, repo) is None


def test_kyc_expired_before_transaction_triggers_rule():
    customer = make_customer(kyc_expiry_date=date(2026, 1, 9))
    repo = _repo(customer)
    _add_credit(repo, "T1", datetime(2026, 1, 10, 10, 0), 10_000_001)
    result = detect_expired_kyc("CUST001", EVAL_DATE, repo)
    assert result is not None
    assert result.raw_score == 15
    assert result.evidence_txn_ids == ("T1",)


def test_kyc_credit_exactly_one_lakh_does_not_trigger():
    customer = make_customer(kyc_expiry_date=date(2026, 1, 9))
    repo = _repo(customer)
    _add_credit(repo, "T1", datetime(2026, 1, 10, 10, 0), 10_000_000)
    assert detect_expired_kyc("CUST001", EVAL_DATE, repo) is None


def test_kyc_adder_only_after_expiry_date():
    expired_customer = make_customer(kyc_expiry_date=date(2026, 1, 9))
    boundary_customer = make_customer(kyc_expiry_date=date(2026, 1, 10))
    assert calculate_kyc_adder(expired_customer, date(2026, 1, 10)) == Decimal("10")
    assert calculate_kyc_adder(boundary_customer, date(2026, 1, 10)) == Decimal("0")
