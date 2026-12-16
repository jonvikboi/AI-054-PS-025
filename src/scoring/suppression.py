"""BR-09 duplicate-alert suppression logic.

A repeat trigger for the same customer and same primary rule within seven days
of a previous alert is merged into the prior alert's open case. Each merge adds
+5 after the risk multiplier, capped at +20 cumulative across the case.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from src.common.constants import (
    OPEN_CASE_STATUSES,
    SUPPRESSION_BONUS_CAP,
    SUPPRESSION_MERGE_BONUS,
    SUPPRESSION_WINDOW_DAYS,
    RuleCode,
)
from src.common.interfaces import AMLReadRepository


ZERO: Decimal = Decimal("0")


@dataclass(frozen=True)
class SuppressionDecision:
    """Result of a BR-09 suppression check for one candidate alert."""

    is_suppressed_merge: bool = False
    merged_into_alert_id: str | None = None
    case_id: str | None = None
    suppression_bonus: Decimal = ZERO


def determine_suppression(
    customer_id: str,
    evaluation_date: date,
    primary_rule_code: RuleCode,
    repository: AMLReadRepository,
) -> SuppressionDecision:
    """Decide whether a candidate alert is suppressed into an open case.

    The seven-day window is inclusive per DEC-008:
    ``0 <= (evaluation_date - prior_alert_date).days <= 7``.
    A prior alert whose case is terminal is not eligible for merging
    (DEC-015); a new alert must be created instead.
    """
    since_date = evaluation_date - timedelta(days=SUPPRESSION_WINDOW_DAYS)
    recent_alerts = repository.get_recent_alerts(
        customer_id,
        primary_rule_code,
        since_date,
        evaluation_date,
    )

    eligible_alerts = [
        alert
        for alert in recent_alerts
        if 0
        <= (evaluation_date - alert.alert_date).days
        <= SUPPRESSION_WINDOW_DAYS
    ]
    if not eligible_alerts:
        return SuppressionDecision()

    eligible_alerts.sort(key=lambda alert: (alert.alert_date, alert.alert_id))
    prior_alert = eligible_alerts[-1]
    if not prior_alert.case_id:
        return SuppressionDecision()

    case = repository.get_case(prior_alert.case_id)
    if case is None:
        open_cases = repository.get_open_cases_for_customer(customer_id)
        case = next(
            (
                candidate
                for candidate in open_cases
                if candidate.case_id == prior_alert.case_id
            ),
            None,
        )
    if case is None or case.status not in OPEN_CASE_STATUSES:
        return SuppressionDecision()

    applied_bonus = Decimal(str(case.suppression_bonus_applied))
    remaining_capacity = SUPPRESSION_BONUS_CAP - applied_bonus
    if remaining_capacity <= ZERO:
        bonus = ZERO
    else:
        bonus = min(SUPPRESSION_MERGE_BONUS, remaining_capacity)

    return SuppressionDecision(
        is_suppressed_merge=True,
        merged_into_alert_id=prior_alert.alert_id,
        case_id=case.case_id,
        suppression_bonus=bonus,
    )
