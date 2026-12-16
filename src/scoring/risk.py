"""BR-08 risk weighting and threshold calculations.

Scoring order follows BR-12 / DEC-015:
    rule scores -> PEP and KYC adders -> risk multiplier -> suppression bonus
    -> alert and priority thresholds.
All arithmetic uses exact ``Decimal`` values (DEC-003).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable

from src.common.constants import (
    ALERT_SCORE_THRESHOLD,
    KYC_EXPIRED_ALERT_ADDER,
    PEP_ALERT_ADDER,
    PRIORITY_SCORE_THRESHOLD,
    RISK_MULTIPLIERS,
    AlertPriority,
    RiskRating,
)
from src.common.models import Customer, RuleResult


ZERO: Decimal = Decimal("0")


@dataclass(frozen=True)
class WeightedScore:
    """Exact score components for one customer evaluation."""

    base_score: Decimal
    pep_adder: Decimal
    kyc_adder: Decimal
    risk_multiplier: Decimal
    pre_multiplier_score: Decimal
    weighted_score: Decimal


def _as_decimal(value: Decimal | int | str) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def calculate_rule_base_score(rule_results: Iterable[RuleResult]) -> Decimal:
    """Sum raw rule scores for all rules that fired."""
    return sum((result.raw_score for result in rule_results), ZERO)


def calculate_pep_adder(customer: Customer) -> Decimal:
    """Return the BR-06 PEP adder for a customer alert."""
    if customer.has_pep_treatment:
        return PEP_ALERT_ADDER
    return ZERO


def calculate_kyc_adder(customer: Customer, evaluation_date: date) -> Decimal:
    """Return the BR-07 expired-KYC adder as of ``evaluation_date``.

    DEC-009: KYC is valid through the expiry date and expired only strictly
    after it.
    """
    if evaluation_date > customer.kyc_expiry_date:
        return KYC_EXPIRED_ALERT_ADDER
    return ZERO


def calculate_weighted_score(
    base_score: Decimal | int | str,
    pep_adder: Decimal | int | str,
    kyc_adder: Decimal | int | str,
    risk_rating: RiskRating | str,
) -> WeightedScore:
    """Apply adders and the customer risk multiplier using exact Decimal math."""
    rating = risk_rating
    if not isinstance(rating, RiskRating):
        rating = RiskRating(str(rating))

    base = _as_decimal(base_score)
    pep = _as_decimal(pep_adder)
    kyc = _as_decimal(kyc_adder)
    multiplier = RISK_MULTIPLIERS[rating]

    pre_multiplier = base + pep + kyc
    weighted = pre_multiplier * multiplier
    return WeightedScore(
        base_score=base,
        pep_adder=pep,
        kyc_adder=kyc,
        risk_multiplier=multiplier,
        pre_multiplier_score=pre_multiplier,
        weighted_score=weighted,
    )


def is_alert_qualifying(final_score: Decimal | int | str) -> bool:
    """Return True when the final weighted score meets the alert threshold."""
    return _as_decimal(final_score) >= ALERT_SCORE_THRESHOLD


def determine_priority(
    final_score: Decimal | int | str,
    str_priority_override: bool = False,
) -> AlertPriority:
    """Return PRIORITY when score >= 70 or the BR-11 STR tag is active."""
    score = _as_decimal(final_score)
    if score >= PRIORITY_SCORE_THRESHOLD or str_priority_override:
        return AlertPriority.PRIORITY
    return AlertPriority.NORMAL
