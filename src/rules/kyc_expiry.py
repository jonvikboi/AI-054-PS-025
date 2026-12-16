"""BR-07 Expired KYC detection rule.

A credit strictly above Rs 1,00,000 on an account whose KYC has expired gives
a BR-07 rule score of 15. Per DEC-009, KYC is valid on the expiry date and is
expired only strictly after it (``txn_date > kyc_expiry_date``).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.common.constants import EXPIRED_KYC_CREDIT_THRESHOLD_PAISE, RuleCode, TransactionType
from src.common.interfaces import AMLReadRepository
from src.common.models import RuleResult
from src.rules.common import make_rule_result


KYC_EXPIRED_RULE_SCORE: Decimal = Decimal("15")


def detect_expired_kyc(
    customer_id: str,
    evaluation_date: date,
    repository: AMLReadRepository,
) -> RuleResult | None:
    """Detect BR-07 expired-KYC credit triggers for ``evaluation_date``."""
    customer = repository.get_customer(customer_id)
    if customer is None:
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
        and txn.txn_type == TransactionType.CREDIT
        and txn.amount_paise > EXPIRED_KYC_CREDIT_THRESHOLD_PAISE
        and txn.txn_date > customer.kyc_expiry_date
    ]
    if not qualifying:
        return None

    details = (
        f"{len(qualifying)} credit transaction(s) above "
        f"{EXPIRED_KYC_CREDIT_THRESHOLD_PAISE} paise after KYC expiry "
        f"{customer.kyc_expiry_date.isoformat()}"
    )
    return make_rule_result(
        RuleCode.BR_07,
        KYC_EXPIRED_RULE_SCORE,
        evaluation_date,
        qualifying,
        details,
    )
