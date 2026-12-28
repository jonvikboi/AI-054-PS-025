"""Tests for BR-09 duplicate-alert suppression."""

from datetime import date, datetime, timedelta
from decimal import Decimal

from src.common.constants import (
    CaseStatus,
    RiskRating,
    RuleCode,
    TransactionChannel,
    TransactionType,
)
from src.scoring.engine import AMLEngine
from src.scoring.suppression import determine_suppression
from tests.test_rules.fakes import (
    FakeAMLReadRepository,
    make_account,
    make_alert,
    make_case,
    make_customer,
    make_txn,
)


PRIOR_DATE = date(2026, 1, 1)


def _repo_with_prior(case=None):
    repo = FakeAMLReadRepository()
    repo.add_customer(make_customer(risk_rating=RiskRating.MEDIUM))
    repo.add_account(make_account())
    repo.add_case(case or make_case())
    repo.add_alert(make_alert(alert_date=PRIOR_DATE))
    return repo


def test_suppression_within_seven_days_merges_with_five_bonus():
    repo = _repo_with_prior()
    decision = determine_suppression(
        "CUST001",
        PRIOR_DATE + timedelta(days=5),
        RuleCode.BR_02,
        repo,
    )
    assert decision.is_suppressed_merge is True
    assert decision.merged_into_alert_id == "ALT-PRIOR"
    assert decision.case_id == "CASE001"
    assert decision.suppression_bonus == Decimal("5")


def test_suppression_exactly_seven_days_is_inclusive():
    repo = _repo_with_prior()
    decision = determine_suppression(
        "CUST001",
        PRIOR_DATE + timedelta(days=7),
        RuleCode.BR_02,
        repo,
    )
    assert decision.is_suppressed_merge is True
    assert decision.suppression_bonus == Decimal("5")


def test_suppression_after_seven_days_does_not_merge():
    repo = _repo_with_prior()
    decision = determine_suppression(
        "CUST001",
        PRIOR_DATE + timedelta(days=8),
        RuleCode.BR_02,
        repo,
    )
    assert decision.is_suppressed_merge is False
    assert decision.merged_into_alert_id is None
    assert decision.suppression_bonus == Decimal("0")


def test_suppression_does_not_merge_into_terminal_case():
    repo = _repo_with_prior(case=make_case(status=CaseStatus.CLOSED_NO_ACTION))
    decision = determine_suppression(
        "CUST001",
        PRIOR_DATE + timedelta(days=2),
        RuleCode.BR_02,
        repo,
    )
    assert decision.is_suppressed_merge is False


def test_suppression_requires_same_rule():
    repo = _repo_with_prior()
    decision = determine_suppression(
        "CUST001",
        PRIOR_DATE + timedelta(days=2),
        RuleCode.BR_03,
        repo,
    )
    assert decision.is_suppressed_merge is False


def test_multiple_merges_cap_at_twenty_cumulative():
    repo = _repo_with_prior()
    applied = 0
    deltas = []
    for merge_number in range(1, 6):
        repo.add_case(
            make_case(
                suppression_bonus_applied=applied,
                suppression_merge_count=merge_number - 1,
            )
        )
        decision = determine_suppression(
            "CUST001",
            PRIOR_DATE + timedelta(days=1),
            RuleCode.BR_02,
            repo,
        )
        assert decision.is_suppressed_merge is True
        deltas.append(int(decision.suppression_bonus))
        applied = min(20, applied + int(decision.suppression_bonus))

    assert deltas == [5, 5, 5, 5, 0]
    assert applied == 20


def test_engine_emits_suppressed_merge_alert_with_bonus_applied():
    repo = FakeAMLReadRepository()
    repo.add_customer(make_customer(risk_rating=RiskRating.HIGH))
    repo.add_account(make_account())
    repo.add_case(make_case())
    repo.add_alert(make_alert(alert_date=date(2026, 1, 1)))
    repo.add_transaction(
        make_txn(
            "T_PRIOR",
            "ACC001",
            datetime(2025, 11, 20, 10, 0),
            1_000,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.NEFT,
        )
    )
    for index in range(3):
        repo.add_transaction(
            make_txn(
                f"T{index + 1}",
                "ACC001",
                datetime(2026, 1, 4 + index, 10, 0),
                95_000_000,
                txn_type=TransactionType.CREDIT,
                channel=TransactionChannel.CASH,
            )
        )

    result = AMLEngine().evaluate_customer(
        "CUST001",
        date(2026, 1, 6),
        repo,
    )
    assert len(result.alerts) == 1
    alert = result.alerts[0]
    assert alert.is_suppressed_merge is True
    assert alert.merged_into_alert_id == "ALT-PRIOR"
    assert alert.case_id == "CASE001"
    assert alert.suppression_bonus == Decimal("5")
    assert alert.base_score == Decimal("40")
    assert alert.risk_multiplier == Decimal("1.5")
    assert alert.final_score == Decimal("60.0") + Decimal("5")
