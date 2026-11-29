-- =============================================================================
-- AI-054 / PS-025 — AML Transaction Monitoring Engine
-- Authoritative SQLite Database Schema (Week 1 Draft — Provisional pending Week 2 sample files)
-- Owner: Joshua Zachary Jose (2462093)
-- Collaborator Contract: Supports Karthik Rajeev's (2462096) AML Detection & Scoring Engine
--
-- IMPORTANT:
--   1. SQLite enforces foreign keys per connection. Every application connection
--      MUST execute `PRAGMA foreign_keys = ON;` immediately upon opening.
--   2. Monetary amounts are stored strictly as INTEGER minor units (paise,
--      where 1 INR = 100 paise) to eliminate binary floating-point errors.
--   3. Dates use ISO-8601 TEXT (`YYYY-MM-DD`); timestamps use ISO-8601 TEXT
--      (`YYYY-MM-DDTHH:MM:SS`) so lexicographical sorting matches chronological order.
-- =============================================================================

PRAGMA foreign_keys = ON;

-- -----------------------------------------------------------------------------
-- 1. CUSTOMERS (Customer-level monitoring, PEP, risk rating, KYC, STR tag)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS customers (
    customer_id                     TEXT PRIMARY KEY,
    full_name                       TEXT NOT NULL CHECK (length(trim(full_name)) > 0),
    risk_rating                     TEXT NOT NULL CHECK (risk_rating IN ('LOW', 'MEDIUM', 'HIGH')),
    is_pep                          INTEGER NOT NULL DEFAULT 0 CHECK (is_pep IN (0, 1)),
    is_pep_family                   INTEGER NOT NULL DEFAULT 0 CHECK (is_pep_family IN (0, 1)),
    related_pep_customer_id         TEXT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
    kyc_expiry_date                 TEXT NOT NULL,
    expected_monthly_turnover_paise INTEGER NOT NULL CHECK (expected_monthly_turnover_paise >= 0),
    str_filed_flag                  INTEGER NOT NULL DEFAULT 0 CHECK (str_filed_flag IN (0, 1)),
    str_priority_until              TEXT NULL,
    created_at                      TEXT NOT NULL,
    CHECK (str_filed_flag = 0 OR str_priority_until IS NOT NULL)
);

-- -----------------------------------------------------------------------------
-- 2. ACCOUNTS (Account-level CTR reporting, open date for <90d turnover rule)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS accounts (
    account_id                      TEXT PRIMARY KEY,
    customer_id                     TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
    account_type                    TEXT NOT NULL CHECK (length(trim(account_type)) > 0),
    branch_code                     TEXT NOT NULL CHECK (length(trim(branch_code)) > 0),
    open_date                       TEXT NOT NULL,
    status                          TEXT NOT NULL DEFAULT 'ACTIVE'
                                        CHECK (status IN ('ACTIVE', 'DORMANT', 'FROZEN', 'CLOSED')),
    expected_monthly_turnover_paise INTEGER NULL
                                        CHECK (expected_monthly_turnover_paise IS NULL OR expected_monthly_turnover_paise >= 0),
    created_at                      TEXT NOT NULL
);

-- -----------------------------------------------------------------------------
-- 3. TRANSACTIONS (Immutable daily transaction ledger)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS transactions (
    txn_id              TEXT PRIMARY KEY,
    account_id          TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE RESTRICT,
    txn_timestamp       TEXT NOT NULL,
    txn_date            TEXT NOT NULL,
    amount_paise        INTEGER NOT NULL CHECK (amount_paise > 0),
    txn_type            TEXT NOT NULL CHECK (txn_type IN ('CREDIT', 'DEBIT')),
    channel             TEXT NOT NULL CHECK (
                            channel IN (
                                'CASH', 'NEFT', 'RTGS', 'IMPS', 'UPI',
                                'CHEQUE', 'WIRE', 'INTERNAL', 'INTEREST', 'OTHER'
                            )
                        ),
    branch_code         TEXT NULL,
    counterparty_id     TEXT NULL,
    counterparty_name   TEXT NULL,
    narrative           TEXT NULL,
    is_bank_interest    INTEGER NOT NULL DEFAULT 0 CHECK (is_bank_interest IN (0, 1)),
    source_file         TEXT NULL,
    ingested_at         TEXT NOT NULL
);

-- -----------------------------------------------------------------------------
-- 4. INGESTION_BATCHES (Audit log & idempotency guard for daily input files)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ingestion_batches (
    batch_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name           TEXT NOT NULL UNIQUE,
    batch_type          TEXT NOT NULL CHECK (
                            batch_type IN ('CUSTOMERS', 'ACCOUNTS', 'TRANSACTIONS', 'CALENDAR', 'COMMANDS')
                        ),
    records_total       INTEGER NOT NULL DEFAULT 0 CHECK (records_total >= 0),
    records_accepted    INTEGER NOT NULL DEFAULT 0 CHECK (records_accepted >= 0),
    records_rejected    INTEGER NOT NULL DEFAULT 0 CHECK (records_rejected >= 0),
    processed_at        TEXT NOT NULL
);

-- -----------------------------------------------------------------------------
-- 5. WORKING_CALENDAR (Bank working-day, holiday & working-Saturday calendar)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS working_calendar (
    cal_date        TEXT PRIMARY KEY,
    is_working_day  INTEGER NOT NULL CHECK (is_working_day IN (0, 1)),
    day_type        TEXT NOT NULL DEFAULT 'REGULAR'
                        CHECK (day_type IN ('REGULAR', 'WEEKEND', 'HOLIDAY', 'WORKING_SATURDAY')),
    description     TEXT NULL
);

-- -----------------------------------------------------------------------------
-- 6. CASES (Customer-level AML investigation cases — BR-09, BR-10, BR-11)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cases (
    case_id                     TEXT PRIMARY KEY,
    customer_id                 TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
    status                      TEXT NOT NULL CHECK (
                                    status IN ('OPEN', 'UNDER_REVIEW', 'ESCALATED', 'STR_FILED', 'CLOSED_NO_ACTION')
                                ),
    priority                    TEXT NOT NULL CHECK (priority IN ('NORMAL', 'PRIORITY')),
    current_score               NUMERIC NOT NULL CHECK (current_score >= 0),
    opened_date                 TEXT NOT NULL,
    opened_at                   TEXT NOT NULL,
    review_due_date             TEXT NOT NULL,
    review_started_date         TEXT NULL,
    escalated_date              TEXT NULL,
    str_due_date                TEXT NULL,
    closed_date                 TEXT NULL,
    suppression_merge_count     INTEGER NOT NULL DEFAULT 0 CHECK (suppression_merge_count >= 0),
    suppression_bonus_applied   INTEGER NOT NULL DEFAULT 0 CHECK (suppression_bonus_applied BETWEEN 0 AND 20),
    updated_at                  TEXT NOT NULL
);

-- -----------------------------------------------------------------------------
-- 7. ALERTS (Scored alert records returned by AML engine — BR-08, BR-09, BR-12)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alerts (
    alert_id                TEXT PRIMARY KEY,
    case_id                 TEXT NOT NULL REFERENCES cases(case_id) ON DELETE RESTRICT,
    customer_id             TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
    primary_rule_code       TEXT NOT NULL CHECK (
                                primary_rule_code IN ('BR-02', 'BR-03', 'BR-04', 'BR-05', 'BR-06', 'BR-07')
                            ),
    alert_date              TEXT NOT NULL,
    base_score              NUMERIC NOT NULL CHECK (base_score >= 0),
    pep_adder               NUMERIC NOT NULL DEFAULT 0 CHECK (pep_adder >= 0),
    kyc_adder               NUMERIC NOT NULL DEFAULT 0 CHECK (kyc_adder >= 0),
    risk_multiplier         NUMERIC NOT NULL CHECK (risk_multiplier IN (0.8, 1.0, 1.5)),
    suppression_bonus       NUMERIC NOT NULL DEFAULT 0 CHECK (suppression_bonus BETWEEN 0 AND 20),
    final_score             NUMERIC NOT NULL CHECK (final_score >= 0),
    priority                TEXT NOT NULL CHECK (priority IN ('NORMAL', 'PRIORITY')),
    is_suppressed_merge     INTEGER NOT NULL DEFAULT 0 CHECK (is_suppressed_merge IN (0, 1)),
    merged_into_alert_id    TEXT NULL REFERENCES alerts(alert_id) ON DELETE RESTRICT,
    str_priority_override   INTEGER NOT NULL DEFAULT 0 CHECK (str_priority_override IN (0, 1)),
    created_at              TEXT NOT NULL,
    CHECK (
        (is_suppressed_merge = 0 AND merged_into_alert_id IS NULL)
        OR (is_suppressed_merge = 1 AND merged_into_alert_id IS NOT NULL)
    )
);

-- -----------------------------------------------------------------------------
-- 8. ALERT_RULE_RESULTS (Per-rule breakdown for multi-rule firings — BR-12)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alert_rule_results (
    rule_result_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id        TEXT NOT NULL REFERENCES alerts(alert_id) ON DELETE CASCADE,
    rule_code       TEXT NOT NULL CHECK (
                        rule_code IN ('BR-02', 'BR-03', 'BR-04', 'BR-05', 'BR-06', 'BR-07')
                    ),
    raw_score       NUMERIC NOT NULL CHECK (raw_score >= 0),
    details         TEXT NULL,
    evaluated_date  TEXT NOT NULL
);

-- -----------------------------------------------------------------------------
-- 9. ALERT_EVIDENCE (Chronological transaction evidence — BR-12)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alert_evidence (
    alert_id        TEXT NOT NULL REFERENCES alerts(alert_id) ON DELETE CASCADE,
    txn_id          TEXT NOT NULL REFERENCES transactions(txn_id) ON DELETE RESTRICT,
    evidence_order  INTEGER NOT NULL CHECK (evidence_order >= 1),
    rule_code       TEXT NULL CHECK (
                        rule_code IS NULL OR rule_code IN ('BR-02', 'BR-03', 'BR-04', 'BR-05', 'BR-06', 'BR-07')
                    ),
    PRIMARY KEY (alert_id, txn_id),
    UNIQUE (alert_id, evidence_order)
);

-- -----------------------------------------------------------------------------
-- 10. CASE_ACTIONS (Full audit trail of applied & rejected case transitions — BR-10)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS case_actions (
    action_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id             TEXT NOT NULL REFERENCES cases(case_id) ON DELETE RESTRICT,
    action_date         TEXT NOT NULL,
    action_timestamp    TEXT NOT NULL,
    from_status         TEXT NOT NULL CHECK (
                            from_status IN ('OPEN', 'UNDER_REVIEW', 'ESCALATED', 'STR_FILED', 'CLOSED_NO_ACTION')
                        ),
    to_status           TEXT NOT NULL CHECK (
                            to_status IN ('OPEN', 'UNDER_REVIEW', 'ESCALATED', 'STR_FILED', 'CLOSED_NO_ACTION')
                        ),
    actor               TEXT NOT NULL DEFAULT 'ANALYST',
    remarks             TEXT NULL,
    outcome             TEXT NOT NULL DEFAULT 'APPLIED' CHECK (outcome IN ('APPLIED', 'REJECTED')),
    rejection_reason    TEXT NULL
);

-- -----------------------------------------------------------------------------
-- 11. SLA_BREACHES (Logged working-day SLA violations — BR-10, BR-11)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sla_breaches (
    breach_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id                 TEXT NOT NULL REFERENCES cases(case_id) ON DELETE RESTRICT,
    breach_type             TEXT NOT NULL CHECK (
                                breach_type IN ('REVIEW_SLA_BREACH', 'STR_FILING_SLA_BREACH')
                            ),
    due_date                TEXT NOT NULL,
    detected_date           TEXT NOT NULL,
    working_days_overdue    INTEGER NOT NULL CHECK (working_days_overdue >= 1),
    logged_at               TEXT NOT NULL,
    UNIQUE (case_id, breach_type)
);

-- -----------------------------------------------------------------------------
-- 12. CTR_RECORDS (Account-level Cash Transaction Reports — BR-01)
--     Threshold: strictly > Rs 10,00,000 (= 100,000,000 paise)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ctr_records (
    ctr_id                  TEXT PRIMARY KEY,
    account_id              TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE RESTRICT,
    customer_id             TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
    report_month            TEXT NOT NULL,
    filing_due_date         TEXT NOT NULL,
    trigger_type            TEXT NOT NULL CHECK (
                                trigger_type IN ('DAILY_CASH', 'MONTHLY_INTEGRALLY_CONNECTED')
                            ),
    trigger_date            TEXT NOT NULL,
    total_cash_amount_paise INTEGER NOT NULL CHECK (total_cash_amount_paise > 100000000),
    transaction_count       INTEGER NOT NULL CHECK (transaction_count >= 1),
    generated_at            TEXT NOT NULL,
    UNIQUE (account_id, report_month, trigger_type, trigger_date)
);

-- -----------------------------------------------------------------------------
-- 13. CTR_TRANSACTIONS (3NF link table for CTR contributing transactions)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ctr_transactions (
    ctr_id          TEXT NOT NULL REFERENCES ctr_records(ctr_id) ON DELETE CASCADE,
    txn_id          TEXT NOT NULL REFERENCES transactions(txn_id) ON DELETE RESTRICT,
    evidence_order  INTEGER NOT NULL CHECK (evidence_order >= 1),
    PRIMARY KEY (ctr_id, txn_id),
    UNIQUE (ctr_id, evidence_order)
);

-- -----------------------------------------------------------------------------
-- 14. STR_RECORDS (Suspicious Transaction Reports — BR-11, irreversible)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS str_records (
    str_id                  TEXT PRIMARY KEY,
    case_id                 TEXT NOT NULL UNIQUE REFERENCES cases(case_id) ON DELETE RESTRICT,
    customer_id             TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
    filed_date              TEXT NOT NULL,
    escalation_date         TEXT NOT NULL,
    due_date                TEXT NOT NULL,
    filed_within_sla        INTEGER NOT NULL CHECK (filed_within_sla IN (0, 1)),
    priority_tag_start_date TEXT NOT NULL,
    priority_tag_end_date   TEXT NOT NULL,
    reason_summary          TEXT NOT NULL CHECK (length(trim(reason_summary)) > 0),
    generated_at            TEXT NOT NULL
);

-- =============================================================================
-- INDEXES (Designed for both Data/Compliance queries and Karthik's AML engine)
-- =============================================================================

-- Account lookup by customer (customer-level monitoring joins)
CREATE INDEX IF NOT EXISTS idx_accounts_customer_id
    ON accounts(customer_id);

-- Chronological account history (BR-03 velocity, BR-04 48h rapid movement, BR-05 dormancy)
CREATE INDEX IF NOT EXISTS idx_transactions_account_timestamp
    ON transactions(account_id, txn_timestamp, txn_id);

-- Daily / monthly date-range scans (BR-01 CTR, daily batch processing)
CREATE INDEX IF NOT EXISTS idx_transactions_txn_date
    ON transactions(txn_date, account_id);

-- Cash-channel account queries (BR-01 CTR, BR-02 structuring)
CREATE INDEX IF NOT EXISTS idx_transactions_account_date_channel
    ON transactions(account_id, txn_date, channel, txn_type);

-- Counterparty matching (BR-04 rapid movement & optional shared-counterparty network)
CREATE INDEX IF NOT EXISTS idx_transactions_counterparty
    ON transactions(counterparty_id, txn_timestamp);

-- Open case & customer case lookups (BR-09 suppression, BR-10 SLA scans)
CREATE INDEX IF NOT EXISTS idx_cases_customer_status
    ON cases(customer_id, status);

CREATE INDEX IF NOT EXISTS idx_cases_status_due_dates
    ON cases(status, review_due_date, str_due_date);

-- Prior alert lookup for 7-day same-customer + same-rule suppression (BR-09)
CREATE INDEX IF NOT EXISTS idx_alerts_customer_rule_date
    ON alerts(customer_id, primary_rule_code, alert_date);

CREATE INDEX IF NOT EXISTS idx_alerts_case_id
    ON alerts(case_id, alert_date);

-- Rule result lookups by alert and rule code
CREATE INDEX IF NOT EXISTS idx_alert_rule_results_alert_id
    ON alert_rule_results(alert_id);

-- Chronological evidence retrieval (BR-12)
CREATE INDEX IF NOT EXISTS idx_alert_evidence_order
    ON alert_evidence(alert_id, evidence_order);

-- Case audit history lookup
CREATE INDEX IF NOT EXISTS idx_case_actions_case_id
    ON case_actions(case_id, action_timestamp);

-- Monthly CTR report generation (BR-01)
CREATE INDEX IF NOT EXISTS idx_ctr_records_month_account
    ON ctr_records(report_month, account_id, trigger_date);

-- Customer STR priority history (BR-11)
CREATE INDEX IF NOT EXISTS idx_str_records_customer_dates
    ON str_records(customer_id, priority_tag_start_date, priority_tag_end_date);

-- =============================================================================
-- INTEGRITY TRIGGERS (Defense-in-depth for BR-10 terminal states & BR-11 STR)
-- =============================================================================

CREATE TRIGGER IF NOT EXISTS trg_prevent_str_record_delete
BEFORE DELETE ON str_records
BEGIN
    SELECT RAISE(ABORT, 'BR-11 violation: STR records cannot be deleted once filed');
END;

CREATE TRIGGER IF NOT EXISTS trg_prevent_str_case_status_change
BEFORE UPDATE OF status ON cases
WHEN OLD.status = 'STR_FILED' AND NEW.status != 'STR_FILED'
BEGIN
    SELECT RAISE(ABORT, 'BR-11 violation: STR_FILED case state is irreversible');
END;

CREATE TRIGGER IF NOT EXISTS trg_prevent_closed_no_action_reopen
BEFORE UPDATE OF status ON cases
WHEN OLD.status = 'CLOSED_NO_ACTION' AND NEW.status != 'CLOSED_NO_ACTION'
BEGIN
    SELECT RAISE(ABORT, 'BR-10 violation: CLOSED_NO_ACTION is a terminal case state');
END;
