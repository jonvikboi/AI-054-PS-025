"""End-to-end unit tests for the AML detection and scoring engine."""

from datetime import date, datetime
from decimal import Decimal

from src.common.constants import (
    AlertPriority,
    RiskRating,
    RuleCode,
    TransactionChannel,
    TransactionType,
)
from src.common.interfaces import AMLEngineProtocol
from src.common.models import STRPriorityStatus
from src.scoring.engine import AMLEngine
from tests.test_rules.fakes import (
    FakeAMLReadRepository,
    make_account,
    make_customer,
    make_txn,
)


EVAL_DATE = date(2026, 1, 31)


def test_engine_implements_shared_protocol():
    assert isinstance(AMLEngine(), AMLEngineProtocol)


def test_evidence_transaction_ids_are_sorted_chronologically():
    repo = FakeAMLReadRepository()
    repo.add_customer(make_customer())
    repo.add_account(make_account(open_date=date(2025, 12, 1)))
    specs = [
        ("T3", datetime(2026, 1, 3, 10, 0)),
        ("T1", datetime(2026, 1, 1, 10, 0)),
        ("T2", datetime(2026, 1, 2, 10, 0)),
    ]
    for txn_id, timestamp in specs:
        repo.add_transaction(
            make_txn(
                txn_id,
                "ACC001",
                timestamp,
                95_000_000,
                txn_type=TransactionType.CREDIT,
                channel=TransactionChannel.CASH,
            )
        )

    result = AMLEngine().evaluate_customer("CUST001", date(2026, 1, 3), repo)
    assert len(result.alerts) == 1
    alert = result.alerts[0]
    assert [item.txn_id for item in alert.evidence] == ["T1", "T2", "T3"]
    assert [item.evidence_order for item in alert.evidence] == [1, 2, 3]
    assert result.rule_results[0].evidence_txn_ids == ("T1", "T2", "T3")


def test_multiple_rules_triggering_for_same_customer_combine_into_one_alert():
    repo = FakeAMLReadRepository()
    repo.add_customer(
        make_customer(
            risk_rating=RiskRating.MEDIUM,
            kyc_expiry_date=date(2025, 12, 31),
            expected_monthly_turnover_paise=1_000_000_000,
        )
    )
    repo.add_account(make_account(open_date=date(2024, 1, 1)))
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
                datetime(2026, 1, 1 + index, 10, 0),
                95_000_000,
                txn_type=TransactionType.CREDIT,
                channel=TransactionChannel.CASH,
            )
        )

    result = AMLEngine().evaluate_customer("CUST001", date(2026, 1, 5), repo)
    assert [item.rule_code for item in result.rule_results] == [
        RuleCode.BR_02,
        RuleCode.BR_07,
    ]
    assert len(result.alerts) == 1
    alert = result.alerts[0]
    assert alert.primary_rule_code == RuleCode.BR_02
    assert alert.base_score == Decimal("55")
    assert alert.pep_adder == Decimal("0")
    assert alert.kyc_adder == Decimal("10")
    assert alert.final_score == Decimal("65")
    assert alert.priority == AlertPriority.NORMAL
    assert [item.txn_id for item in alert.evidence] == ["T1", "T2", "T3"]


def test_engine_alert_threshold_exactly_fifty_with_pep_adder():
    repo = FakeAMLReadRepository()
    repo.add_customer(
        make_customer(
            risk_rating=RiskRating.MEDIUM,
            expected_monthly_turnover_paise=20_000_000,
            is_pep=True,
        )
    )
    repo.add_account(make_account(open_date=date(2024, 1, 1)))
    repo.add_transaction(
        make_txn(
            "T_PRIOR",
            "ACC001",
            datetime(2025, 12, 20, 10, 0),
            1_000,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.NEFT,
        )
    )
    for index in range(4):
        repo.add_transaction(
            make_txn(
                f"T{index + 1}",
                "ACC001",
                datetime(2026, 1, 5 + index, 10, 0),
                16_000_000,
                txn_type=TransactionType.CREDIT,
                channel=TransactionChannel.NEFT,
            )
        )

    result = AMLEngine().evaluate_customer("CUST001", EVAL_DATE, repo)
    assert len(result.alerts) == 1
    alert = result.alerts[0]
    assert alert.base_score == Decimal("30")
    assert alert.pep_adder == Decimal("20")
    assert alert.risk_multiplier == Decimal("1.0")
    assert alert.final_score == Decimal("50.0")
    assert alert.priority == AlertPriority.NORMAL


def test_engine_priority_score_exactly_seventy():
    repo = FakeAMLReadRepository()
    repo.add_customer(
        make_customer(
            risk_rating=RiskRating.MEDIUM,
            expected_monthly_turnover_paise=90_000_000,
        )
    )
    repo.add_account(make_account(open_date=date(2024, 1, 1)))
    repo.add_transaction(
        make_txn(
            "T_PRIOR",
            "ACC001",
            datetime(2025, 12, 20, 10, 0),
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
                datetime(2026, 1, 10 + index, 10, 0),
                95_000_000,
                txn_type=TransactionType.CREDIT,
                channel=TransactionChannel.CASH,
            )
        )

    result = AMLEngine().evaluate_customer("CUST001", EVAL_DATE, repo)
    assert [item.rule_code for item in result.rule_results] == [
        RuleCode.BR_02,
        RuleCode.BR_03,
    ]
    alert = result.alerts[0]
    assert alert.base_score == Decimal("70")
    assert alert.final_score == Decimal("70")
    assert alert.priority == AlertPriority.PRIORITY


def test_engine_str_priority_override_sets_priority():
    repo = FakeAMLReadRepository()
    repo.add_customer(
        make_customer(
            risk_rating=RiskRating.MEDIUM,
            expected_monthly_turnover_paise=20_000_000,
            is_pep=True,
        )
    )
    repo.add_account(make_account(open_date=date(2024, 1, 1)))
    repo.add_transaction(
        make_txn(
            "T_PRIOR",
            "ACC001",
            datetime(2025, 12, 20, 10, 0),
            1_000,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.NEFT,
        )
    )
    for index in range(4):
        repo.add_transaction(
            make_txn(
                f"T{index + 1}",
                "ACC001",
                datetime(2026, 1, 5 + index, 10, 0),
                16_000_000,
                txn_type=TransactionType.CREDIT,
                channel=TransactionChannel.NEFT,
            )
        )
    repo.str_statuses["CUST001"] = STRPriorityStatus(
        customer_id="CUST001",
        is_str_filed=True,
        is_priority_active=True,
        priority_until=date(2026, 6, 30),
    )

    result = AMLEngine().evaluate_customer("CUST001", EVAL_DATE, repo)
    alert = result.alerts[0]
    assert alert.final_score == Decimal("50.0")
    assert alert.priority == AlertPriority.PRIORITY
    assert alert.str_priority_override is True


def test_evaluate_daily_batch_is_sorted_and_handles_missing_customer():
    repo = FakeAMLReadRepository()
    results = AMLEngine().evaluate_daily_batch(
        EVAL_DATE,
        ["CUST002", "CUST001", "CUST002"],
        repo,
    )
    assert [item.customer_id for item in results] == ["CUST001", "CUST002"]
    assert all(item.alerts == () for item in results)


def test_pep_rule_generates_independent_alert_below_general_threshold():
    repo = FakeAMLReadRepository()
    repo.add_customer(
        make_customer(
            risk_rating=RiskRating.LOW,
            is_pep=True,
            expected_monthly_turnover_paise=1_000_000_000,
        )
    )
    repo.add_account(make_account(open_date=date(2024, 1, 1)))
    repo.add_transaction(
        make_txn(
            "PEP_PRIOR",
            "ACC001",
            datetime(2025, 6, 1, 10, 0),
            1_000,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.NEFT,
        )
    )
    repo.add_transaction(
        make_txn(
            "PEP_TXN",
            "ACC001",
            datetime(2026, 1, 10, 10, 0),
            50_000_001,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.NEFT,
        )
    )

    result = AMLEngine().evaluate_customer("CUST001", EVAL_DATE, repo)

    assert len(result.alerts) == 1
    alert = result.alerts[0]
    assert alert.primary_rule_code == RuleCode.BR_06
    assert alert.base_score == Decimal("20")
    assert alert.pep_adder == Decimal("20")
    assert alert.final_score == Decimal("32.0")
    assert alert.priority == AlertPriority.NORMAL


def test_expired_kyc_rule_generates_independent_alert_below_general_threshold():
    repo = FakeAMLReadRepository()
    repo.add_customer(
        make_customer(
            risk_rating=RiskRating.LOW,
            kyc_expiry_date=date(2026, 1, 9),
            expected_monthly_turnover_paise=1_000_000_000,
        )
    )
    repo.add_account(make_account(open_date=date(2024, 1, 1)))
    repo.add_transaction(
        make_txn(
            "KYC_PRIOR",
            "ACC001",
            datetime(2025, 6, 1, 10, 0),
            1_000,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.NEFT,
        )
    )
    repo.add_transaction(
        make_txn(
            "KYC_TXN",
            "ACC001",
            datetime(2026, 1, 10, 10, 0),
            10_000_001,
            txn_type=TransactionType.CREDIT,
            channel=TransactionChannel.NEFT,
        )
    )

    result = AMLEngine().evaluate_customer("CUST001", EVAL_DATE, repo)

    assert len(result.alerts) == 1
    alert = result.alerts[0]
    assert alert.primary_rule_code == RuleCode.BR_07
    assert alert.base_score == Decimal("15")
    assert alert.kyc_adder == Decimal("10")
    assert alert.final_score == Decimal("20.0")
    assert alert.priority == AlertPriority.NORMAL

