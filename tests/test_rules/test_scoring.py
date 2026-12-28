"""Tests for BR-08 risk weighting, thresholds and priority."""

from decimal import Decimal

from src.common.constants import AlertPriority, RiskRating
from src.scoring.risk import (
    calculate_weighted_score,
    determine_priority,
    is_alert_qualifying,
)


def test_risk_multipliers_for_high_medium_low():
    high = calculate_weighted_score(40, 0, 0, RiskRating.HIGH)
    medium = calculate_weighted_score(40, 0, 0, RiskRating.MEDIUM)
    low = calculate_weighted_score(40, 0, 0, RiskRating.LOW)

    assert high.risk_multiplier == Decimal("1.5")
    assert high.weighted_score == Decimal("60.0")
    assert medium.risk_multiplier == Decimal("1.0")
    assert medium.weighted_score == Decimal("40.0")
    assert low.risk_multiplier == Decimal("0.8")
    assert low.weighted_score == Decimal("32.0")


def test_weighted_score_exactly_fifty_for_low_risk():
    result = calculate_weighted_score(
        Decimal("62.5"),
        Decimal("0"),
        Decimal("0"),
        RiskRating.LOW,
    )
    assert result.weighted_score == Decimal("50.0")
    assert is_alert_qualifying(result.weighted_score) is True


def test_weighted_score_below_fifty_is_not_qualifying():
    result = calculate_weighted_score(
        Decimal("62.4"),
        Decimal("0"),
        Decimal("0"),
        RiskRating.LOW,
    )
    assert result.weighted_score < Decimal("50.0")
    assert is_alert_qualifying(result.weighted_score) is False


def test_pep_and_kyc_adders_apply_before_multiplier():
    result = calculate_weighted_score(40, 20, 10, RiskRating.MEDIUM)
    assert result.pre_multiplier_score == Decimal("70")
    assert result.weighted_score == Decimal("70")

    low = calculate_weighted_score(40, 20, 10, RiskRating.LOW)
    assert low.weighted_score == Decimal("56.0")


def test_priority_threshold_exactly_seventy():
    assert determine_priority(Decimal("70.0")) == AlertPriority.PRIORITY
    assert determine_priority(Decimal("69.9")) == AlertPriority.NORMAL
    assert determine_priority(Decimal("50.0")) == AlertPriority.NORMAL


def test_str_priority_override_makes_alert_priority():
    assert (
        determine_priority(Decimal("20.0"), str_priority_override=True)
        == AlertPriority.PRIORITY
    )
