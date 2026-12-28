"""BR-06 Politically Exposed Person (PEP) detection rule.

PEP treatment applies to direct PEPs and listed family members through
``Customer.has_pep_treatment``. A single transaction strictly above
Rs 5,00,000 gives a BR-06 rule score of 20. The BR-06 PEP alert adder is
applied separately by the scoring engine to every alert for a PEP customer.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.common.constants import PEP_SINGLE_TXN_THRESHOLD_PAISE, RuleCode
from src.common.interfaces import AMLReadRepository
from src.common.models import RuleResult
from src.rules.common import make_rule_result


PEP_RULE_SCORE: Decimal = Decimal("20")


def detect_pep(
    customer_id: str,
    evaluation_date: date,
    repository: AMLReadRepository,
) -> RuleResult | None:
    """Detect BR-06 PEP single-transaction triggers for ``evaluation_date``."""
    customer = repository.get_customer(customer_id)
    if customer is None or not customer.has_pep_treatment:
        return None

    transactions = repository.get_transactions_by_customer(
        customer_id,
        start_date=None,
        end_date=evaluation_date,
        include_bank_interest=True,
    )
    qualifying = [
        txn
        for txn in transactions
        if txn.txn_date <= evaluation_date
        and txn.amount_paise > PEP_SINGLE_TXN_THRESHOLD_PAISE
    ]
    if not qualifying:
        return None

    details = (
        f"PEP customer with {len(qualifying)} transaction(s) strictly above "
        f"{PEP_SINGLE_TXN_THRESHOLD_PAISE} paise"
    )
    return make_rule_result(
        RuleCode.BR_06,
        PEP_RULE_SCORE,
        evaluation_date,
        qualifying,
        details,
    )
