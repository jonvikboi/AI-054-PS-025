"""In-memory fake AMLReadRepository and factory helpers for rule tests."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal

from src.common.constants import (
    OPEN_CASE_STATUSES,
    AccountStatus,
    AlertPriority,
    CaseStatus,
    RiskRating,
    RuleCode,
    TransactionChannel,
    TransactionType,
)
from src.common.models import (
    Account,
    Alert,
    Case,
    Customer,
    STRPriorityStatus,
    Transaction,
)


class FakeAMLReadRepository:
    """In-memory implementation of ``AMLReadRepository`` for unit tests."""

    def __init__(self) -> None:
        self.customers: dict[str, Customer] = {}
        self.accounts: dict[str, Account] = {}
        self.transactions: list[Transaction] = []
        self.alerts: list[Alert] = []
        self.cases: dict[str, Case] = {}
        self.str_statuses: dict[str, STRPriorityStatus] = {}

    def add_customer(self, customer: Customer) -> Customer:
        self.customers[customer.customer_id] = customer
        return customer

    def add_account(self, account: Account) -> Account:
        self.accounts[account.account_id] = account
        return account

    def add_transaction(self, transaction: Transaction) -> Transaction:
        self.transactions.append(transaction)
        return transaction

    def add_alert(self, alert: Alert) -> Alert:
        self.alerts.append(alert)
        return alert

    def add_case(self, case: Case) -> Case:
        self.cases[case.case_id] = case
        return case

    def get_customer(self, customer_id: str) -> Customer | None:
        return self.customers.get(customer_id)

    def list_customers(self) -> list[Customer]:
        return sorted(self.customers.values(), key=lambda item: item.customer_id)

    def get_account(self, account_id: str) -> Account | None:
        return self.accounts.get(account_id)

    def get_accounts_by_customer(self, customer_id: str) -> list[Account]:
        return sorted(
            (
                account
                for account in self.accounts.values()
                if account.customer_id == customer_id
            ),
            key=lambda item: item.account_id,
        )

    def get_transactions_by_account(
        self,
        account_id: str,
        start_date: date | None = None,
        end_date: date | None = None,
        include_bank_interest: bool = True,
    ) -> list[Transaction]:
        result = []
        for txn in self.transactions:
            if txn.account_id != account_id:
                continue
            if start_date is not None and txn.txn_date < start_date:
                continue
            if end_date is not None and txn.txn_date > end_date:
                continue
            if not include_bank_interest and txn.is_bank_interest:
                continue
            result.append(txn)
        return sorted(result, key=lambda item: (item.txn_timestamp, item.txn_id))

    def get_transactions_by_customer(
        self,
        customer_id: str,
        start_date: date | None = None,
        end_date: date | None = None,
        include_bank_interest: bool = True,
    ) -> list[Transaction]:
        account_ids = {
            account.account_id
            for account in self.accounts.values()
            if account.customer_id == customer_id
        }
        result = []
        for txn in self.transactions:
            if txn.account_id not in account_ids:
                continue
            if start_date is not None and txn.txn_date < start_date:
                continue
            if end_date is not None and txn.txn_date > end_date:
                continue
            if not include_bank_interest and txn.is_bank_interest:
                continue
            result.append(txn)
        return sorted(result, key=lambda item: (item.txn_timestamp, item.txn_id))

    def get_transactions_by_timestamp_window(
        self,
        account_id: str,
        start_ts: datetime,
        end_ts: datetime,
        include_bank_interest: bool = True,
    ) -> list[Transaction]:
        result = []
        for txn in self.transactions:
            if txn.account_id != account_id:
                continue
            if not (start_ts <= txn.txn_timestamp <= end_ts):
                continue
            if not include_bank_interest and txn.is_bank_interest:
                continue
            result.append(txn)
        return sorted(result, key=lambda item: (item.txn_timestamp, item.txn_id))

    def get_last_qualifying_transaction_before(
        self,
        account_id: str,
        before_date: date,
    ) -> Transaction | None:
        candidates = [
            txn
            for txn in self.transactions
            if txn.account_id == account_id
            and not txn.is_bank_interest
            and txn.channel != TransactionChannel.INTEREST
            and txn.txn_date < before_date
        ]
        if not candidates:
            return None
        return max(candidates, key=lambda item: (item.txn_timestamp, item.txn_id))

    def get_recent_alerts(
        self,
        customer_id: str,
        rule_code: RuleCode,
        since_date: date,
        until_date: date,
    ) -> list[Alert]:
        result = [
            alert
            for alert in self.alerts
            if alert.customer_id == customer_id
            and alert.primary_rule_code == rule_code
            and since_date <= alert.alert_date <= until_date
        ]
        return sorted(result, key=lambda item: (item.alert_date, item.alert_id))

    def get_open_cases_for_customer(self, customer_id: str) -> list[Case]:
        result = [
            case
            for case in self.cases.values()
            if case.customer_id == customer_id
            and case.status in OPEN_CASE_STATUSES
        ]
        return sorted(result, key=lambda item: (item.opened_date, item.case_id))

    def get_case(self, case_id: str) -> Case | None:
        return self.cases.get(case_id)

    def get_str_priority_status(
        self,
        customer_id: str,
        as_of_date: date,
    ) -> STRPriorityStatus:
        return self.str_statuses.get(
            customer_id,
            STRPriorityStatus(
                customer_id=customer_id,
                is_str_filed=False,
                is_priority_active=False,
                priority_until=None,
            ),
        )


def make_customer(
    customer_id: str = "CUST001",
    *,
    risk_rating: RiskRating = RiskRating.MEDIUM,
    kyc_expiry_date: date = date(2027, 12, 31),
    expected_monthly_turnover_paise: int = 100_000_000,
    is_pep: bool = False,
    is_pep_family: bool = False,
    related_pep_customer_id: str | None = None,
) -> Customer:
    return Customer(
        customer_id=customer_id,
        full_name=f"Customer {customer_id}",
        risk_rating=risk_rating,
        kyc_expiry_date=kyc_expiry_date,
        expected_monthly_turnover_paise=expected_monthly_turnover_paise,
        is_pep=is_pep,
        is_pep_family=is_pep_family,
        related_pep_customer_id=related_pep_customer_id,
    )


def make_account(
    account_id: str = "ACC001",
    customer_id: str = "CUST001",
    *,
    branch_code: str = "BR001",
    open_date: date = date(2024, 1, 1),
    status: AccountStatus = AccountStatus.ACTIVE,
    expected_monthly_turnover_paise: int | None = None,
) -> Account:
    return Account(
        account_id=account_id,
        customer_id=customer_id,
        account_type="SAVINGS",
        branch_code=branch_code,
        open_date=open_date,
        status=status,
        expected_monthly_turnover_paise=expected_monthly_turnover_paise,
    )


def make_txn(
    txn_id: str,
    account_id: str,
    timestamp: datetime,
    amount_paise: int,
    *,
    txn_type: TransactionType = TransactionType.CREDIT,
    channel: TransactionChannel = TransactionChannel.CASH,
    branch_code: str | None = None,
    counterparty_id: str | None = None,
    counterparty_name: str | None = None,
    is_bank_interest: bool = False,
) -> Transaction:
    return Transaction(
        txn_id=txn_id,
        account_id=account_id,
        txn_timestamp=timestamp,
        txn_date=timestamp.date(),
        amount_paise=amount_paise,
        txn_type=txn_type,
        channel=channel,
        branch_code=branch_code,
        counterparty_id=counterparty_id,
        counterparty_name=counterparty_name,
        is_bank_interest=is_bank_interest,
    )


def make_alert(
    alert_id: str = "ALT-PRIOR",
    customer_id: str = "CUST001",
    *,
    primary_rule_code: RuleCode = RuleCode.BR_02,
    alert_date: date = date(2026, 1, 1),
    case_id: str | None = "CASE001",
    final_score: Decimal = Decimal("60.0"),
) -> Alert:
    return Alert(
        alert_id=alert_id,
        customer_id=customer_id,
        primary_rule_code=primary_rule_code,
        alert_date=alert_date,
        base_score=Decimal("40"),
        pep_adder=Decimal("0"),
        kyc_adder=Decimal("0"),
        risk_multiplier=Decimal("1.0"),
        suppression_bonus=Decimal("0"),
        final_score=final_score,
        priority=AlertPriority.NORMAL,
        case_id=case_id,
    )


def make_case(
    case_id: str = "CASE001",
    customer_id: str = "CUST001",
    *,
    status: CaseStatus = CaseStatus.OPEN,
    opened_date: date = date(2026, 1, 1),
    suppression_bonus_applied: int = 0,
    suppression_merge_count: int = 0,
    current_score: Decimal = Decimal("60.0"),
) -> Case:
    return Case(
        case_id=case_id,
        customer_id=customer_id,
        status=status,
        priority=AlertPriority.NORMAL,
        current_score=current_score,
        opened_date=opened_date,
        opened_at=datetime.combine(opened_date, time.min),
        review_due_date=opened_date,
        suppression_merge_count=suppression_merge_count,
        suppression_bonus_applied=suppression_bonus_applied,
    )
