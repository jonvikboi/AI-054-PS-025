"""Shared immutable domain models (dataclasses) for AI-054 / PS-025.

JOINT CONTRACT FILE: Covers all 12 agreed entities (Customer, Account, Transaction,
RuleResult, Alert, AlertEvidence, Case, CaseAction, WorkingDay, CTRRecord,
STRRecord, SLABreach) plus boundary DTOs exchanged between Joshua's backend and
Karthik's AML detection/scoring engine.

Conventions:
- Monetary fields use exact `int` minor units (`*_paise`, 1 INR = 100 paise).
- Score fields use `decimal.Decimal` (never `float`).
- Temporal fields use `datetime.date` / `datetime.datetime`.
- Dataclasses are frozen so repository query results cannot be accidentally
  mutated across module boundaries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from src.common.constants import (
    AccountStatus,
    AlertPriority,
    BatchType,
    CaseActionOutcome,
    CaseStatus,
    CTRTriggerType,
    DayType,
    RiskRating,
    RuleCode,
    SLABreachType,
    TransactionChannel,
    TransactionType,
)


def _ensure_non_empty(value: str, field_name: str) -> None:
    if not value or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def _ensure_int_paise(value: int, field_name: str, *, allow_zero: bool = True) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field_name} must be an int (paise), got {type(value).__name__}")
    if allow_zero and value < 0:
        raise ValueError(f"{field_name} must be >= 0 paise, got {value}")
    if not allow_zero and value <= 0:
        raise ValueError(f"{field_name} must be > 0 paise, got {value}")


def _ensure_decimal_score(value: Decimal, field_name: str) -> None:
    if not isinstance(value, Decimal):
        raise TypeError(f"{field_name} must be a Decimal, got {type(value).__name__}")
    if value < Decimal("0"):
        raise ValueError(f"{field_name} must be >= 0, got {value}")


# -----------------------------------------------------------------------------
# 1. Core Data Entities (Owned by Joshua; read by Karthik)
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class Customer:
    """Customer-level profile carrying KYC, PEP, risk rating, and STR priority tag."""

    customer_id: str
    full_name: str
    risk_rating: RiskRating
    kyc_expiry_date: date
    expected_monthly_turnover_paise: int
    is_pep: bool = False
    is_pep_family: bool = False
    related_pep_customer_id: str | None = None
    str_filed_flag: bool = False
    str_priority_until: date | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        _ensure_non_empty(self.customer_id, "customer_id")
        _ensure_non_empty(self.full_name, "full_name")
        _ensure_int_paise(
            self.expected_monthly_turnover_paise,
            "expected_monthly_turnover_paise",
            allow_zero=True,
        )
        if self.str_filed_flag and self.str_priority_until is None:
            raise ValueError("str_priority_until is required when str_filed_flag is True")

    @property
    def has_pep_treatment(self) -> bool:
        """Return True if BR-06 PEP rules apply directly or via listed family linkage."""
        return self.is_pep or self.is_pep_family or (self.related_pep_customer_id is not None)


@dataclass(frozen=True)
class Account:
    """Account-level entity used for transactions, <90-day age rule, and BR-01 CTR."""

    account_id: str
    customer_id: str
    account_type: str
    branch_code: str
    open_date: date
    status: AccountStatus = AccountStatus.ACTIVE
    expected_monthly_turnover_paise: int | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        _ensure_non_empty(self.account_id, "account_id")
        _ensure_non_empty(self.customer_id, "customer_id")
        _ensure_non_empty(self.account_type, "account_type")
        _ensure_non_empty(self.branch_code, "branch_code")
        if self.expected_monthly_turnover_paise is not None:
            _ensure_int_paise(
                self.expected_monthly_turnover_paise,
                "expected_monthly_turnover_paise",
                allow_zero=True,
            )


@dataclass(frozen=True)
class Transaction:
    """Immutable financial transaction record ingested from daily batch files."""

    txn_id: str
    account_id: str
    txn_timestamp: datetime
    txn_date: date
    amount_paise: int
    txn_type: TransactionType
    channel: TransactionChannel
    branch_code: str | None = None
    counterparty_id: str | None = None
    counterparty_name: str | None = None
    narrative: str | None = None
    is_bank_interest: bool = False
    source_file: str | None = None
    ingested_at: datetime | None = None

    def __post_init__(self) -> None:
        _ensure_non_empty(self.txn_id, "txn_id")
        _ensure_non_empty(self.account_id, "account_id")
        _ensure_int_paise(self.amount_paise, "amount_paise", allow_zero=False)


@dataclass(frozen=True)
class WorkingDay:
    """Single calendar entry controlling working-day SLA deadlines (BR-10, BR-11)."""

    cal_date: date
    is_working_day: bool
    day_type: DayType = DayType.REGULAR
    description: str | None = None


# -----------------------------------------------------------------------------
# 2. AML Evaluation & Alert Entities (Produced by Karthik; persisted by Joshua)
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class RuleResult:
    """Output of an individual AML detection rule evaluation (BR-02 to BR-07)."""

    rule_code: RuleCode
    raw_score: Decimal
    evaluated_date: date
    evidence_txn_ids: tuple[str, ...] = ()
    details: str = ""
    rule_result_id: int | None = None

    def __post_init__(self) -> None:
        _ensure_decimal_score(self.raw_score, "raw_score")


@dataclass(frozen=True)
class AlertEvidence:
    """Chronologically ordered transaction evidence linked to an alert (BR-12)."""

    alert_id: str
    txn_id: str
    evidence_order: int
    rule_code: RuleCode | None = None

    def __post_init__(self) -> None:
        _ensure_non_empty(self.alert_id, "alert_id")
        _ensure_non_empty(self.txn_id, "txn_id")
        if self.evidence_order < 1:
            raise ValueError(f"evidence_order must be >= 1, got {self.evidence_order}")


@dataclass(frozen=True)
class Alert:
    """Scored AML alert returned by Karthik's engine and persisted by Joshua's backend."""

    alert_id: str
    customer_id: str
    primary_rule_code: RuleCode
    alert_date: date
    base_score: Decimal
    pep_adder: Decimal
    kyc_adder: Decimal
    risk_multiplier: Decimal
    suppression_bonus: Decimal
    final_score: Decimal
    priority: AlertPriority
    case_id: str | None = None
    is_suppressed_merge: bool = False
    merged_into_alert_id: str | None = None
    str_priority_override: bool = False
    rule_results: tuple[RuleResult, ...] = ()
    evidence: tuple[AlertEvidence, ...] = ()
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        _ensure_non_empty(self.alert_id, "alert_id")
        _ensure_non_empty(self.customer_id, "customer_id")
        _ensure_decimal_score(self.base_score, "base_score")
        _ensure_decimal_score(self.pep_adder, "pep_adder")
        _ensure_decimal_score(self.kyc_adder, "kyc_adder")
        _ensure_decimal_score(self.risk_multiplier, "risk_multiplier")
        _ensure_decimal_score(self.suppression_bonus, "suppression_bonus")
        _ensure_decimal_score(self.final_score, "final_score")
        if self.is_suppressed_merge and not self.merged_into_alert_id:
            raise ValueError("merged_into_alert_id is required when is_suppressed_merge is True")
        if not self.is_suppressed_merge and self.merged_into_alert_id is not None:
            raise ValueError("merged_into_alert_id must be None when is_suppressed_merge is False")


# -----------------------------------------------------------------------------
# 3. Case Management & SLA Entities (Owned by Joshua — BR-10, BR-11)
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class Case:
    """Customer-level AML investigation case tracking lifecycle state and SLA dates."""

    case_id: str
    customer_id: str
    status: CaseStatus
    priority: AlertPriority
    current_score: Decimal
    opened_date: date
    opened_at: datetime
    review_due_date: date
    review_started_date: date | None = None
    escalated_date: date | None = None
    str_due_date: date | None = None
    closed_date: date | None = None
    suppression_merge_count: int = 0
    suppression_bonus_applied: int = 0
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        _ensure_non_empty(self.case_id, "case_id")
        _ensure_non_empty(self.customer_id, "customer_id")
        _ensure_decimal_score(self.current_score, "current_score")
        if self.suppression_merge_count < 0:
            raise ValueError("suppression_merge_count must be >= 0")
        if not (0 <= self.suppression_bonus_applied <= 20):
            raise ValueError("suppression_bonus_applied must be between 0 and 20")


@dataclass(frozen=True)
class CaseAction:
    """Audit log entry for an applied or rejected case state transition (BR-10)."""

    case_id: str
    action_date: date
    action_timestamp: datetime
    from_status: CaseStatus
    to_status: CaseStatus
    actor: str = "ANALYST"
    remarks: str = ""
    outcome: CaseActionOutcome = CaseActionOutcome.APPLIED
    rejection_reason: str | None = None
    action_id: int | None = None

    def __post_init__(self) -> None:
        _ensure_non_empty(self.case_id, "case_id")
        _ensure_non_empty(self.actor, "actor")


@dataclass(frozen=True)
class SLABreach:
    """Logged working-day SLA breach on a case (BR-10, BR-11)."""

    case_id: str
    breach_type: SLABreachType
    due_date: date
    detected_date: date
    working_days_overdue: int
    logged_at: datetime
    breach_id: int | None = None

    def __post_init__(self) -> None:
        _ensure_non_empty(self.case_id, "case_id")
        if self.working_days_overdue < 1:
            raise ValueError("working_days_overdue must be >= 1")


# -----------------------------------------------------------------------------
# 4. Regulatory Reporting Entities (Owned by Joshua — BR-01, BR-11)
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class CTRRecord:
    """Account-level Cash Transaction Report record (BR-01, strictly > Rs 10 lakh)."""

    ctr_id: str
    account_id: str
    customer_id: str
    report_month: str
    filing_due_date: date
    trigger_type: CTRTriggerType
    trigger_date: date
    total_cash_amount_paise: int
    transaction_count: int
    evidence_txn_ids: tuple[str, ...] = ()
    generated_at: datetime | None = None

    def __post_init__(self) -> None:
        _ensure_non_empty(self.ctr_id, "ctr_id")
        _ensure_non_empty(self.account_id, "account_id")
        _ensure_non_empty(self.customer_id, "customer_id")
        _ensure_non_empty(self.report_month, "report_month")
        _ensure_int_paise(self.total_cash_amount_paise, "total_cash_amount_paise", allow_zero=False)
        if self.transaction_count < 1:
            raise ValueError("transaction_count must be >= 1")


@dataclass(frozen=True)
class STRRecord:
    """Irreversible Suspicious Transaction Report filed for an escalated case (BR-11)."""

    str_id: str
    case_id: str
    customer_id: str
    filed_date: date
    escalation_date: date
    due_date: date
    filed_within_sla: bool
    priority_tag_start_date: date
    priority_tag_end_date: date
    reason_summary: str
    generated_at: datetime | None = None

    def __post_init__(self) -> None:
        _ensure_non_empty(self.str_id, "str_id")
        _ensure_non_empty(self.case_id, "case_id")
        _ensure_non_empty(self.customer_id, "customer_id")
        _ensure_non_empty(self.reason_summary, "reason_summary")


# -----------------------------------------------------------------------------
# 5. Cross-Module Boundary DTOs
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class STRPriorityStatus:
    """Engine-facing BR-11 customer priority status as of an evaluation date."""

    customer_id: str
    is_str_filed: bool
    is_priority_active: bool
    priority_until: date | None = None


@dataclass(frozen=True)
class EvaluationResult:
    """Structured result returned by Karthik's AML engine for a customer evaluation."""

    evaluation_date: date
    customer_id: str
    alerts: tuple[Alert, ...] = ()
    rule_results: tuple[RuleResult, ...] = ()


@dataclass(frozen=True)
class ValidationErrorRecord:
    """Row-level validation failure captured during CSV/command ingestion."""

    source_file: str
    row_number: int
    field_name: str
    message: str
    raw_identifier: str | None = None


@dataclass(frozen=True)
class IngestionSummary:
    """Summary returned after processing a single customer/transaction/calendar file."""

    file_name: str
    batch_type: BatchType
    records_total: int
    records_accepted: int
    records_rejected: int
    errors: tuple[ValidationErrorRecord, ...] = field(default_factory=tuple)
