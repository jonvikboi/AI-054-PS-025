"""Shared Python interfaces (Protocols) and domain exceptions for AI-054 / PS-025.

JOINT CONTRACT FILE: Defines the clean boundary between:
  - Joshua Zachary Jose (2462093): Data repository, working calendar, case/SLA/STR
    management, CTR calculation, command orchestration, and reporting.
  - Karthik Rajeev (2462096): AML detection rules (BR-02..BR-07), risk scoring
    (BR-08), alert suppression logic (BR-09), and scoring precedence (BR-12).

Architectural Rule (Persistence Ownership):
  Only Joshua's repository writes to SQLite. Karthik's AML engine receives an
  `AMLReadRepository` for read-only historical/context queries and returns pure
  `EvaluationResult` objects containing `Alert` / `RuleResult` instances. This
  allows both teammates to build and unit-test independently using test doubles.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Protocol, Sequence, runtime_checkable

from src.common.constants import BatchType, CaseStatus, RuleCode
from src.common.models import (
    Account,
    Alert,
    Case,
    CaseAction,
    CTRRecord,
    Customer,
    EvaluationResult,
    IngestionSummary,
    SLABreach,
    STRPriorityStatus,
    STRRecord,
    Transaction,
    WorkingDay,
)


# -----------------------------------------------------------------------------
# Shared Domain Exceptions
# -----------------------------------------------------------------------------
class AMLSystemError(Exception):
    """Base exception for all domain and persistence errors in AI-054 / PS-025."""


class ValidationError(AMLSystemError):
    """Raised when input data violates schema, type, range, or referential rules."""


class DuplicateRecordError(AMLSystemError):
    """Raised when attempting to insert a duplicate customer, account, txn, or batch."""


class RecordNotFoundError(AMLSystemError):
    """Raised when a referenced customer, account, alert, or case does not exist."""


class InvalidCaseTransitionError(AMLSystemError):
    """Raised when a requested case transition violates BR-10 state rules."""


class IrreversibleStateError(InvalidCaseTransitionError):
    """Raised when an operation attempts to modify or reverse a terminal/STR_FILED case."""


class MissingCalendarDateError(AMLSystemError):
    """Raised when working-day SLA arithmetic requires a date absent from working_calendar."""


# -----------------------------------------------------------------------------
# 1. Read-Only Repository Interface (Implemented by Joshua; Consumed by Karthik)
# -----------------------------------------------------------------------------
@runtime_checkable
class AMLReadRepository(Protocol):
    """Read-only historical and profile queries exposed to the AML detection engine.

    All returned transaction lists MUST be deterministically sorted in
    chronological order: `(txn_timestamp ASC, txn_id ASC)`.
    """

    def get_customer(self, customer_id: str) -> Customer | None:
        """Fetch a customer profile by ID, or None if not registered."""
        ...

    def list_customers(self) -> list[Customer]:
        """Return all registered customers ordered by `customer_id ASC`."""
        ...

    def get_account(self, account_id: str) -> Account | None:
        """Fetch a single account by ID, or None if not registered."""
        ...

    def get_accounts_by_customer(self, customer_id: str) -> list[Account]:
        """Return all accounts belonging to `customer_id`, ordered by `account_id ASC`."""
        ...

    def get_transactions_by_account(
        self,
        account_id: str,
        start_date: date | None = None,
        end_date: date | None = None,
        include_bank_interest: bool = True,
    ) -> list[Transaction]:
        """Return chronological transactions for an account within inclusive date bounds."""
        ...

    def get_transactions_by_customer(
        self,
        customer_id: str,
        start_date: date | None = None,
        end_date: date | None = None,
        include_bank_interest: bool = True,
    ) -> list[Transaction]:
        """Return chronological transactions across all accounts of a customer."""
        ...

    def get_transactions_by_timestamp_window(
        self,
        account_id: str,
        start_ts: datetime,
        end_ts: datetime,
        include_bank_interest: bool = True,
    ) -> list[Transaction]:
        """Return chronological transactions within an exact inclusive timestamp window.

        Supports BR-04 rapid movement (exact 48-hour window check).
        """
        ...

    def get_last_qualifying_transaction_before(
        self,
        account_id: str,
        before_date: date,
    ) -> Transaction | None:
        """Return the most recent non-interest transaction strictly before `before_date`.

        Supports BR-05 12-month dormancy verification while excluding bank interest.
        """
        ...

    def get_recent_alerts(
        self,
        customer_id: str,
        rule_code: RuleCode,
        since_date: date,
        until_date: date,
    ) -> list[Alert]:
        """Return prior alerts for `(customer_id, rule_code)` within `[since_date, until_date]`.

        Supports BR-09 7-day same-customer, same-rule suppression checks.
        Ordered by `(alert_date ASC, alert_id ASC)`.
        """
        ...

    def get_open_cases_for_customer(self, customer_id: str) -> list[Case]:
        """Return non-terminal cases (`OPEN`, `UNDER_REVIEW`, `ESCALATED`) for a customer."""
        ...

    def get_case(self, case_id: str) -> Case | None:
        """Fetch a case by ID, or None if not found."""
        ...

    def get_str_priority_status(
        self,
        customer_id: str,
        as_of_date: date,
    ) -> STRPriorityStatus:
        """Return whether `customer_id` has an active 6-month BR-11 STR priority tag."""
        ...


# -----------------------------------------------------------------------------
# 2. Write Repository Interface (Owned and Called Exclusively by Joshua)
# -----------------------------------------------------------------------------
@runtime_checkable
class AMLWriteRepository(AMLReadRepository, Protocol):
    """Full persistence interface owned by Joshua's backend layer.

    Implementations MUST use parameterized SQL, enforce `PRAGMA foreign_keys = ON`,
    and wrap multi-table updates in atomic SQLite transactions.
    """

    def save_customer(self, customer: Customer) -> None:
        """Insert a new customer; raise DuplicateRecordError on duplicate ID."""
        ...

    def save_account(self, account: Account) -> None:
        """Insert a new account; raise RecordNotFoundError if customer missing."""
        ...

    def save_transactions(self, transactions: Sequence[Transaction]) -> int:
        """Atomically persist validated transactions; return inserted count."""
        ...

    def save_working_days(self, working_days: Sequence[WorkingDay]) -> int:
        """Persist working-day calendar entries; return inserted/updated count."""
        ...

    def is_batch_processed(self, file_name: str) -> bool:
        """Return True if `file_name` was already recorded in `ingestion_batches`."""
        ...

    def record_ingestion_batch(self, summary: IngestionSummary) -> None:
        """Persist file-level ingestion metadata for audit and idempotency."""
        ...

    def save_case(self, case: Case) -> None:
        """Persist a newly opened investigation case."""
        ...

    def update_case(self, case: Case) -> None:
        """Update an existing non-terminal case's status, score, priority, or SLA dates."""
        ...

    def save_alert(self, alert: Alert) -> None:
        """Atomically persist an alert along with its rule results and chronological evidence."""
        ...

    def save_case_action(self, action: CaseAction) -> int:
        """Append an applied or rejected transition to `case_actions`; return `action_id`."""
        ...

    def save_sla_breach(self, breach: SLABreach) -> int | None:
        """Log an SLA breach idempotently (unique per `case_id` + `breach_type`)."""
        ...

    def save_ctr_record(self, ctr: CTRRecord) -> None:
        """Atomically persist a CTR record and its ordered contributing transactions."""
        ...

    def save_str_record(self, str_record: STRRecord) -> None:
        """Persist an irreversible STR record (at most one per escalated case)."""
        ...

    def update_customer_str_tag(
        self,
        customer_id: str,
        priority_until: date,
    ) -> None:
        """Set `str_filed_flag = 1` and extend `str_priority_until` to max(existing, priority_until)."""
        ...


# -----------------------------------------------------------------------------
# 3. AML Detection Engine Interface (Implemented by Karthik; Called by Joshua)
# -----------------------------------------------------------------------------
@runtime_checkable
class AMLEngineProtocol(Protocol):
    """Contract implemented by Karthik's AML detection & risk scoring engine.

    Joshua's CLI orchestrator invokes this interface after ingesting daily
    transactions and passes the resulting `EvaluationResult` objects to the
    case management and persistence layers.
    """

    def evaluate_customer(
        self,
        customer_id: str,
        evaluation_date: date,
        repository: AMLReadRepository,
    ) -> EvaluationResult:
        """Evaluate BR-02..BR-09 & BR-12 for one customer as of `evaluation_date`."""
        ...

    def evaluate_daily_batch(
        self,
        evaluation_date: date,
        customer_ids: Sequence[str],
        repository: AMLReadRepository,
    ) -> list[EvaluationResult]:
        """Evaluate a deterministically ordered batch of customers for `evaluation_date`."""
        ...


# -----------------------------------------------------------------------------
# 4. Working Calendar & Case Management Interfaces (Implemented by Joshua)
# -----------------------------------------------------------------------------
@runtime_checkable
class WorkingCalendarProtocol(Protocol):
    """Working-day arithmetic service driven by `working_calendar` (BR-10, BR-11)."""

    def is_working_day(self, target_date: date) -> bool:
        """Return True if `target_date` is a bank working day; raise MissingCalendarDateError if unknown."""
        ...

    def add_working_days(self, start_date: date, working_days: int) -> date:
        """Advance `start_date` by `working_days` working days (strictly > 0)."""
        ...

    def count_working_days_between(self, start_date: date, end_date: date) -> int:
        """Count working days strictly after `start_date` up to and including `end_date`."""
        ...


@runtime_checkable
class CaseManagerProtocol(Protocol):
    """Case lifecycle, SLA tracking, and STR filing service (BR-10, BR-11)."""

    def process_alert(self, alert: Alert, processing_date: date) -> Case:
        """Open a new case or merge a suppressed alert into the customer's existing open case."""
        ...

    def transition_case(
        self,
        case_id: str,
        to_status: CaseStatus,
        action_date: date,
        actor: str = "ANALYST",
        remarks: str = "",
    ) -> CaseAction:
        """Validate and apply a BR-10 state transition, logging any SLA breach or rejection."""
        ...

    def file_str(
        self,
        case_id: str,
        filed_date: date,
        reason_summary: str,
        actor: str = "ANALYST",
    ) -> STRRecord:
        """Atomically file an irreversible STR (BR-11), tag customer for 6 months, and check SLA."""
        ...


@runtime_checkable
class CTRCalculatorProtocol(Protocol):
    """Account-level Cash Transaction Report calculator (BR-01)."""

    def calculate_monthly_ctrs(self, report_month: str) -> list[CTRRecord]:
        """Compute deterministic daily and monthly integrally connected CTRs for `YYYY-MM`."""
        ...
