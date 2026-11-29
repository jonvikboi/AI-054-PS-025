"""Shared constants, enumerations, and business-rule thresholds for AI-054 / PS-025.

JOINT CONTRACT FILE: Changes must be reviewed by both Joshua Zachary Jose (2462093)
and Karthik Rajeev (2462096) before modifying.

Monetary thresholds are defined strictly in INTEGER minor units (paise, where
1 INR = 100 paise). Scoring weights and thresholds use `decimal.Decimal` so no
IEEE-754 floating-point drift can occur.
"""

from __future__ import annotations

from decimal import Decimal
from enum import Enum


# -----------------------------------------------------------------------------
# Currency Precision
# -----------------------------------------------------------------------------
PAISE_PER_RUPEE: int = 100


# -----------------------------------------------------------------------------
# Shared Enumerations (1-to-1 aligned with database/schema.sql CHECK constraints)
# -----------------------------------------------------------------------------
class RiskRating(str, Enum):
    """Customer risk category driving BR-08 score multipliers."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class AccountStatus(str, Enum):
    """Operational lifecycle state of a bank account."""

    ACTIVE = "ACTIVE"
    DORMANT = "DORMANT"
    FROZEN = "FROZEN"
    CLOSED = "CLOSED"


class TransactionType(str, Enum):
    """Direction of funds movement relative to the account."""

    CREDIT = "CREDIT"
    DEBIT = "DEBIT"


class TransactionChannel(str, Enum):
    """Payment channel or ledger origin of a transaction."""

    CASH = "CASH"
    NEFT = "NEFT"
    RTGS = "RTGS"
    IMPS = "IMPS"
    UPI = "UPI"
    CHEQUE = "CHEQUE"
    WIRE = "WIRE"
    INTERNAL = "INTERNAL"
    INTEREST = "INTEREST"
    OTHER = "OTHER"


class RuleCode(str, Enum):
    """AML detection rule codes that can generate or contribute to alerts."""

    BR_02 = "BR-02"  # Structuring
    BR_03 = "BR-03"  # Velocity
    BR_04 = "BR-04"  # Rapid movement
    BR_05 = "BR-05"  # Dormant reactivation
    BR_06 = "BR-06"  # PEP
    BR_07 = "BR-07"  # Expired KYC


class AlertPriority(str, Enum):
    """Alert and case urgency level (BR-08, BR-10, BR-11)."""

    NORMAL = "NORMAL"
    PRIORITY = "PRIORITY"


class CaseStatus(str, Enum):
    """Five-state AML investigation case lifecycle (BR-10, BR-11)."""

    OPEN = "OPEN"
    UNDER_REVIEW = "UNDER_REVIEW"
    ESCALATED = "ESCALATED"
    STR_FILED = "STR_FILED"
    CLOSED_NO_ACTION = "CLOSED_NO_ACTION"


class CaseActionOutcome(str, Enum):
    """Audit outcome recorded for each attempted case state transition."""

    APPLIED = "APPLIED"
    REJECTED = "REJECTED"


class SLABreachType(str, Enum):
    """Working-day SLA breach classifications (BR-10, BR-11)."""

    REVIEW_SLA_BREACH = "REVIEW_SLA_BREACH"
    STR_FILING_SLA_BREACH = "STR_FILING_SLA_BREACH"


class DayType(str, Enum):
    """Working calendar day classification (supports working Saturdays)."""

    REGULAR = "REGULAR"
    WEEKEND = "WEEKEND"
    HOLIDAY = "HOLIDAY"
    WORKING_SATURDAY = "WORKING_SATURDAY"


class CTRTriggerType(str, Enum):
    """Trigger basis for a Cash Transaction Report record (BR-01)."""

    DAILY_CASH = "DAILY_CASH"
    MONTHLY_INTEGRALLY_CONNECTED = "MONTHLY_INTEGRALLY_CONNECTED"


class BatchType(str, Enum):
    """Input file categories tracked in `ingestion_batches`."""

    CUSTOMERS = "CUSTOMERS"
    ACCOUNTS = "ACCOUNTS"
    TRANSACTIONS = "TRANSACTIONS"
    CALENDAR = "CALENDAR"
    COMMANDS = "COMMANDS"


# -----------------------------------------------------------------------------
# Monetary Thresholds (INTEGER paise — 1 INR = 100 paise)
# -----------------------------------------------------------------------------
CTR_THRESHOLD_PAISE: int = 100_000_000                 # Rs 10,00,000 (BR-01 strictly >)
STRUCTURING_MIN_PAISE: int = 90_000_000                # Rs  9,00,000 (BR-02 inclusive)
STRUCTURING_MAX_PAISE: int = 99_999_900                # Rs  9,99,999 (BR-02 inclusive)
NEW_ACCOUNT_EXPECTED_TURNOVER_PAISE: int = 20_000_000  # Rs  2,00,000 (BR-03 < 90 days)
RAPID_MOVEMENT_MIN_CREDIT_PAISE: int = 20_000_000      # Rs  2,00,000 (BR-04 strictly >)
DORMANT_REACTIVATION_THRESHOLD_PAISE: int = 50_000_000 # Rs  5,00,000 (BR-05 strictly >)
PEP_SINGLE_TXN_THRESHOLD_PAISE: int = 50_000_000       # Rs  5,00,000 (BR-06 strictly >)
EXPIRED_KYC_CREDIT_THRESHOLD_PAISE: int = 10_000_000   # Rs  1,00,000 (BR-07 strictly >)


# -----------------------------------------------------------------------------
# Scoring, Multiplier & Suppression Parameters (exact Decimal arithmetic)
# -----------------------------------------------------------------------------
RISK_MULTIPLIERS: dict[RiskRating, Decimal] = {
    RiskRating.HIGH: Decimal("1.5"),
    RiskRating.MEDIUM: Decimal("1.0"),
    RiskRating.LOW: Decimal("0.8"),
}

ALERT_SCORE_THRESHOLD: Decimal = Decimal("50.0")       # BR-08: >= 50 generates alert
PRIORITY_SCORE_THRESHOLD: Decimal = Decimal("70.0")    # BR-08: >= 70 is PRIORITY

PEP_ALERT_ADDER: Decimal = Decimal("20")               # BR-06: +20 on every alert
KYC_EXPIRED_ALERT_ADDER: Decimal = Decimal("10")       # BR-07: +10 on applicable alerts

SUPPRESSION_WINDOW_DAYS: int = 7                       # BR-09: 7-day window (see DEC-008)
SUPPRESSION_MERGE_BONUS: Decimal = Decimal("5")        # BR-09: +5 per merge
SUPPRESSION_BONUS_CAP: Decimal = Decimal("20")         # BR-09: capped at +20


# -----------------------------------------------------------------------------
# Time Window & Compliance SLA Parameters
# -----------------------------------------------------------------------------
CTR_FILING_DAY_OF_FOLLOWING_MONTH: int = 15            # BR-01: 15th of next month
STRUCTURING_MIN_DEPOSIT_COUNT: int = 3                 # BR-02: >= 3 deposits
STRUCTURING_WINDOW_DAYS: int = 7                       # BR-02: rolling 7 days (see DEC-008)
STRUCTURING_MULTI_BRANCH_MIN: int = 2                  # BR-02: >= 2 branches
VELOCITY_WINDOW_DAYS: int = 30                         # BR-03: rolling 30 days
NEW_ACCOUNT_AGE_DAYS: int = 90                         # BR-03: < 90 days uses Rs 2L
RAPID_MOVEMENT_WINDOW_HOURS: int = 48                  # BR-04: within 48 hours
RAPID_MOVEMENT_OUTFLOW_RATIO: Decimal = Decimal("0.80")# BR-04: >= 80% transferred out
DORMANCY_INACTIVITY_MONTHS: int = 12                   # BR-05: 12 months inactive
DORMANCY_REACTIVATION_WINDOW_DAYS: int = 30            # BR-05: within 30 days

NORMAL_REVIEW_SLA_WORKING_DAYS: int = 2                # BR-10: OPEN -> UNDER_REVIEW
PRIORITY_REVIEW_SLA_WORKING_DAYS: int = 1              # BR-10: PRIORITY OPEN -> UNDER_REVIEW
STR_FILING_SLA_WORKING_DAYS: int = 7                   # BR-10 / BR-11: ESCALATED -> STR_FILED
STR_PRIORITY_MONTHS: int = 6                           # BR-11: 6-month PRIORITY tag (see DEC-012)


# -----------------------------------------------------------------------------
# Case State Machine Transition Map (BR-10 & BR-11)
# -----------------------------------------------------------------------------
VALID_CASE_TRANSITIONS: dict[CaseStatus, frozenset[CaseStatus]] = {
    CaseStatus.OPEN: frozenset({CaseStatus.UNDER_REVIEW}),
    CaseStatus.UNDER_REVIEW: frozenset({CaseStatus.ESCALATED, CaseStatus.CLOSED_NO_ACTION}),
    CaseStatus.ESCALATED: frozenset({CaseStatus.STR_FILED, CaseStatus.CLOSED_NO_ACTION}),
    CaseStatus.STR_FILED: frozenset(),                 # Terminal & irreversible (BR-11)
    CaseStatus.CLOSED_NO_ACTION: frozenset(),          # Terminal (BR-10)
}

OPEN_CASE_STATUSES: frozenset[CaseStatus] = frozenset(
    {CaseStatus.OPEN, CaseStatus.UNDER_REVIEW, CaseStatus.ESCALATED}
)

TERMINAL_CASE_STATUSES: frozenset[CaseStatus] = frozenset(
    {CaseStatus.STR_FILED, CaseStatus.CLOSED_NO_ACTION}
)
