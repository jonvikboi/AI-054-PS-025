"""Main AML detection and scoring engine (implements AMLEngineProtocol).

The engine evaluates BR-02 through BR-07 through the read-only repository
interface, applies BR-06/BR-07 adders and the BR-08 risk multiplier, applies
BR-09 suppression, checks thresholds and returns deterministic alerts with
chronological BR-12 evidence.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Sequence

from src.common.constants import RuleCode
from src.common.interfaces import AMLReadRepository
from src.common.models import (
    Alert,
    AlertEvidence,
    EvaluationResult,
    RuleResult,
    Transaction,
)
from src.rules import (
    detect_dormant_activity,
    detect_expired_kyc,
    detect_pep,
    detect_rapid_movement,
    detect_structuring,
    detect_velocity,
)
from src.rules.common import RULE_CODE_ORDER
from src.scoring.risk import (
    calculate_kyc_adder,
    calculate_pep_adder,
    calculate_rule_base_score,
    calculate_weighted_score,
    determine_priority,
    is_alert_qualifying,
)
from src.scoring.suppression import determine_suppression


ZERO: Decimal = Decimal("0")

RULE_DETECTORS = (
    detect_structuring,
    detect_velocity,
    detect_rapid_movement,
    detect_dormant_activity,
    detect_pep,
    detect_expired_kyc,
)


def _make_alert_id(
    customer_id: str,
    evaluation_date: date,
    primary_rule_code: RuleCode,
) -> str:
    """Build a deterministic alert ID from evaluation data."""
    return (
        f"ALT-{evaluation_date.isoformat()}-"
        f"{customer_id}-{primary_rule_code.value}"
    )


def _select_primary_rule(rule_results: Sequence[RuleResult]) -> RuleCode:
    """Pick the highest-scoring rule; break ties by fixed rule order."""
    ordered = sorted(
        rule_results,
        key=lambda result: (
            -result.raw_score,
            RULE_CODE_ORDER[result.rule_code],
        ),
    )
    return ordered[0].rule_code


def _build_evidence(
    alert_id: str,
    rule_results: Sequence[RuleResult],
    transactions: Sequence[Transaction],
) -> tuple[AlertEvidence, ...]:
    """Build chronological, de-duplicated evidence ordered by timestamp then ID."""
    txn_by_id = {txn.txn_id: txn for txn in transactions}

    rule_for_txn: dict[str, RuleCode] = {}
    evidence_ids: set[str] = set()
    for result in sorted(
        rule_results,
        key=lambda item: RULE_CODE_ORDER[item.rule_code],
    ):
        for txn_id in result.evidence_txn_ids:
            evidence_ids.add(txn_id)
            rule_for_txn.setdefault(txn_id, result.rule_code)

    def sort_key(txn_id: str) -> tuple[datetime, str]:
        txn = txn_by_id.get(txn_id)
        if txn is None:
            return (datetime.max, txn_id)
        return (txn.txn_timestamp, txn.txn_id)

    ordered_ids = sorted(evidence_ids, key=sort_key)
    return tuple(
        AlertEvidence(
            alert_id=alert_id,
            txn_id=txn_id,
            evidence_order=index,
            rule_code=rule_for_txn.get(txn_id),
        )
        for index, txn_id in enumerate(ordered_ids, start=1)
    )


class AMLEngine:
    """Deterministic AML rule evaluation and scoring engine."""

    def evaluate_customer(
        self,
        customer_id: str,
        evaluation_date: date,
        repository: AMLReadRepository,
    ) -> EvaluationResult:
        """Evaluate BR-02..BR-09 and BR-12 for one customer on a date."""
        if not isinstance(customer_id, str) or not customer_id.strip():
            raise ValueError("customer_id must be a non-empty string")

        customer = repository.get_customer(customer_id)
        if customer is None:
            return EvaluationResult(
                evaluation_date=evaluation_date,
                customer_id=customer_id,
            )

        detected: list[RuleResult] = []
        for detector in RULE_DETECTORS:
            result = detector(customer_id, evaluation_date, repository)
            if result is not None:
                detected.append(result)
        detected.sort(key=lambda item: RULE_CODE_ORDER[item.rule_code])
        rule_results = tuple(detected)

        if not rule_results:
            return EvaluationResult(
                evaluation_date=evaluation_date,
                customer_id=customer_id,
            )

        base_score = calculate_rule_base_score(rule_results)
        pep_adder = calculate_pep_adder(customer)
        kyc_adder = calculate_kyc_adder(customer, evaluation_date)
        breakdown = calculate_weighted_score(
            base_score,
            pep_adder,
            kyc_adder,
            customer.risk_rating,
        )

        primary_rule_code = _select_primary_rule(rule_results)
        suppression = determine_suppression(
            customer_id,
            evaluation_date,
            primary_rule_code,
            repository,
        )
        suppression_bonus = suppression.suppression_bonus
        final_score = breakdown.weighted_score + suppression_bonus

        # BR-06 and BR-07 explicitly require independent alerts when their
        # qualifying transaction conditions are met. These rule-triggered
        # alerts are emitted even when risk weighting leaves the score below
        # the general BR-08 threshold. The numeric score is not inflated.
        independent_alert_rule_codes = {RuleCode.BR_06, RuleCode.BR_07}
        has_independent_alert_trigger = any(
            result.rule_code in independent_alert_rule_codes
            for result in rule_results
        )
        if not is_alert_qualifying(final_score) and not has_independent_alert_trigger:
            return EvaluationResult(
                evaluation_date=evaluation_date,
                customer_id=customer_id,
                alerts=(),
                rule_results=rule_results,
            )

        str_priority_status = repository.get_str_priority_status(
            customer_id,
            evaluation_date,
        )
        str_priority_override = bool(
            str_priority_status is not None
            and str_priority_status.is_priority_active
        )
        priority = determine_priority(final_score, str_priority_override)

        alert_id = _make_alert_id(
            customer_id,
            evaluation_date,
            primary_rule_code,
        )
        transactions = repository.get_transactions_by_customer(
            customer_id,
            start_date=None,
            end_date=evaluation_date,
            include_bank_interest=True,
        )
        evidence = _build_evidence(alert_id, rule_results, transactions)

        alert = Alert(
            alert_id=alert_id,
            customer_id=customer_id,
            primary_rule_code=primary_rule_code,
            alert_date=evaluation_date,
            base_score=breakdown.base_score,
            pep_adder=breakdown.pep_adder,
            kyc_adder=breakdown.kyc_adder,
            risk_multiplier=breakdown.risk_multiplier,
            suppression_bonus=suppression_bonus,
            final_score=final_score,
            priority=priority,
            case_id=(
                suppression.case_id if suppression.is_suppressed_merge else None
            ),
            is_suppressed_merge=suppression.is_suppressed_merge,
            merged_into_alert_id=(
                suppression.merged_into_alert_id
                if suppression.is_suppressed_merge
                else None
            ),
            str_priority_override=str_priority_override,
            rule_results=rule_results,
            evidence=evidence,
        )
        return EvaluationResult(
            evaluation_date=evaluation_date,
            customer_id=customer_id,
            alerts=(alert,),
            rule_results=rule_results,
        )

    def evaluate_daily_batch(
        self,
        evaluation_date: date,
        customer_ids: Sequence[str],
        repository: AMLReadRepository,
    ) -> list[EvaluationResult]:
        """Evaluate a deterministic, de-duplicated customer batch."""
        ordered_customer_ids = sorted({cid for cid in customer_ids})
        return [
            self.evaluate_customer(cid, evaluation_date, repository)
            for cid in ordered_customer_ids
        ]


AMLEngineImpl = AMLEngine
