# Database Design — AI-054 / PS-025

- **Author:** Joshua Zachary Jose (2462093)
- **Collaborator Contract:** Provides read/write persistence supporting Karthik Rajeev's (2462096) AML Detection & Scoring Engine
- **DDL Source:** [database/schema.sql](../database/schema.sql)
- **Status:** Week 1 Draft (Provisional pending Week 2 official sample files)

---

## 1. Architectural Principles

1. **SQLite Standard-Library Persistence (`sqlite3`):** Zero external database server required, reproducible across teammate machines, and ideal for deterministic batch/command-file processing.
2. **Strict Foreign-Key Enforcement:** SQLite disables foreign-key enforcement by default per connection. Every connection opened by `src/data_management/database.py` (Week 2) MUST immediately execute `PRAGMA foreign_keys = ON;`.
3. **Customer-Level Monitoring vs. Account-Level Reporting:**
   - **Customer-level:** Risk rating (BR-08), PEP/family status (BR-06), KYC expiry (BR-07), alert suppression (BR-09), investigation cases & SLAs (BR-10), and 6-month `STR_FILED` priority tagging (BR-11) are stored and evaluated at the `customers` level.
   - **Account-level:** Daily and monthly Cash Transaction Reports (BR-01) and account age `< 90 days` (BR-03) are tracked at the `accounts` level, with transactions linked to `accounts(account_id)`.
4. **Exact Monetary Arithmetic (`DEC-001`):** Every monetary column uses `INTEGER` minor units (`*_paise`, where `1 INR = 100 paise`). IEEE-754 floating-point (`REAL`) is never used for currency. For example, `Rs 10,00,000.00` is stored as `100000000`.
5. **ISO-8601 Temporal Ordering (`DEC-002`):** Dates (`YYYY-MM-DD`) and timestamps (`YYYY-MM-DDTHH:MM:SS`) are stored as normalized ISO-8601 `TEXT`, ensuring lexicographical `ORDER BY` and range predicates (`BETWEEN`, `>=`, `<=`) match exact chronological order (BR-12).
6. **Defense-in-Depth Integrity:** Business invariants are enforced both in Python domain modules and via SQLite `CHECK`, `UNIQUE`, `FOREIGN KEY (... ON DELETE RESTRICT)`, and `BEFORE UPDATE/DELETE` triggers (preventing reversal of `STR_FILED` or reopening of `CLOSED_NO_ACTION`).

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    CUSTOMERS ||--o{ ACCOUNTS : owns
    CUSTOMERS ||--o{ CUSTOMERS : "related_pep"
    ACCOUNTS ||--o{ TRANSACTIONS : records

    CUSTOMERS ||--o{ CASES : "monitored_in"
    CUSTOMERS ||--o{ ALERTS : "triggers"
    CASES ||--o{ ALERTS : aggregates
    ALERTS ||--o{ ALERTS : "suppressed_merge_into"
    ALERTS ||--o{ ALERT_RULE_RESULTS : "scored_by"
    ALERTS ||--o{ ALERT_EVIDENCE : cites
    TRANSACTIONS ||--o{ ALERT_EVIDENCE : "evidences"

    CASES ||--o{ CASE_ACTIONS : "audited_by"
    CASES ||--o{ SLA_BREACHES : "violates"

    ACCOUNTS ||--o{ CTR_RECORDS : "reported_in"
    CUSTOMERS ||--o{ CTR_RECORDS : "holder_of"
    CTR_RECORDS ||--o{ CTR_TRANSACTIONS : includes
    TRANSACTIONS ||--o{ CTR_TRANSACTIONS : "contributes_to"

    CASES ||--o| STR_RECORDS : "results_in"
    CUSTOMERS ||--o{ STR_RECORDS : "tagged_by"

    CUSTOMERS {
        TEXT customer_id PK
        TEXT full_name
        TEXT risk_rating
        INTEGER is_pep
        INTEGER is_pep_family
        TEXT related_pep_customer_id FK
        TEXT kyc_expiry_date
        INTEGER expected_monthly_turnover_paise
        INTEGER str_filed_flag
        TEXT str_priority_until
        TEXT created_at
    }

    ACCOUNTS {
        TEXT account_id PK
        TEXT customer_id FK
        TEXT account_type
        TEXT branch_code
        TEXT open_date
        TEXT status
        INTEGER expected_monthly_turnover_paise
        TEXT created_at
    }

    TRANSACTIONS {
        TEXT txn_id PK
        TEXT account_id FK
        TEXT txn_timestamp
        TEXT txn_date
        INTEGER amount_paise
        TEXT txn_type
        TEXT channel
        TEXT branch_code
        TEXT counterparty_id
        TEXT counterparty_name
        TEXT narrative
        INTEGER is_bank_interest
        TEXT source_file
        TEXT ingested_at
    }

    INGESTION_BATCHES {
        INTEGER batch_id PK
        TEXT file_name UK
        TEXT batch_type
        INTEGER records_total
        INTEGER records_accepted
        INTEGER records_rejected
        TEXT processed_at
    }

    WORKING_CALENDAR {
        TEXT cal_date PK
        INTEGER is_working_day
        TEXT day_type
        TEXT description
    }

    CASES {
        TEXT case_id PK
        TEXT customer_id FK
        TEXT status
        TEXT priority
        NUMERIC current_score
        TEXT opened_date
        TEXT opened_at
        TEXT review_due_date
        TEXT review_started_date
        TEXT escalated_date
        TEXT str_due_date
        TEXT closed_date
        INTEGER suppression_merge_count
        INTEGER suppression_bonus_applied
        TEXT updated_at
    }

    ALERTS {
        TEXT alert_id PK
        TEXT case_id FK
        TEXT customer_id FK
        TEXT primary_rule_code
        TEXT alert_date
        NUMERIC base_score
        NUMERIC pep_adder
        NUMERIC kyc_adder
        NUMERIC risk_multiplier
        NUMERIC suppression_bonus
        NUMERIC final_score
        TEXT priority
        INTEGER is_suppressed_merge
        TEXT merged_into_alert_id FK
        INTEGER str_priority_override
        TEXT created_at
    }

    ALERT_RULE_RESULTS {
        INTEGER rule_result_id PK
        TEXT alert_id FK
        TEXT rule_code
        NUMERIC raw_score
        TEXT details
        TEXT evaluated_date
    }

    ALERT_EVIDENCE {
        TEXT alert_id PK
        TEXT txn_id PK
        INTEGER evidence_order
        TEXT rule_code
    }

    CASE_ACTIONS {
        INTEGER action_id PK
        TEXT case_id FK
        TEXT action_date
        TEXT action_timestamp
        TEXT from_status
        TEXT to_status
        TEXT actor
        TEXT remarks
        TEXT outcome
        TEXT rejection_reason
    }

    SLA_BREACHES {
        INTEGER breach_id PK
        TEXT case_id FK
        TEXT breach_type
        TEXT due_date
        TEXT detected_date
        INTEGER working_days_overdue
        TEXT logged_at
    }

    CTR_RECORDS {
        TEXT ctr_id PK
        TEXT account_id FK
        TEXT customer_id FK
        TEXT report_month
        TEXT filing_due_date
        TEXT trigger_type
        TEXT trigger_date
        INTEGER total_cash_amount_paise
        INTEGER transaction_count
        TEXT generated_at
    }

    CTR_TRANSACTIONS {
        TEXT ctr_id PK
        TEXT txn_id PK
        INTEGER evidence_order
    }

    STR_RECORDS {
        TEXT str_id PK
        TEXT case_id UK
        TEXT customer_id FK
        TEXT filed_date
        TEXT escalation_date
        TEXT due_date
        INTEGER filed_within_sla
        TEXT priority_tag_start_date
        TEXT priority_tag_end_date
        TEXT reason_summary
        TEXT generated_at
    }
```

> **Note on standalone reference/audit tables:** `WORKING_CALENDAR` and `INGESTION_BATCHES` do not hold foreign keys to operational rows by design — `WORKING_CALENDAR` acts as a date lookup dimension for SLA calculations across all cases/STRs, and `INGESTION_BATCHES` records file-level batch metadata and idempotency history.

---

## 3. Table Specifications & Business Rule Mapping

### 3.1 Core Data Tables (Owner: Joshua — Read by Karthik)

| Table | Primary Key | Foreign Keys | Key Constraints | Rules Supported |
| --- | --- | --- | --- | --- |
| `customers` | `customer_id` | `related_pep_customer_id -> customers(customer_id)` | `risk_rating IN ('LOW','MEDIUM','HIGH')`; `is_pep`, `is_pep_family`, `str_filed_flag` in `{0,1}`; `str_filed_flag = 0 OR str_priority_until IS NOT NULL`; non-negative turnover | BR-03, BR-06, BR-07, BR-08, BR-11 |
| `accounts` | `account_id` | `customer_id -> customers(customer_id)` | `status IN ('ACTIVE','DORMANT','FROZEN','CLOSED')`; non-empty `account_type`, `branch_code`; optional account-level turnover override | BR-01, BR-02, BR-03, BR-05 |
| `transactions` | `txn_id` | `account_id -> accounts(account_id)` | `amount_paise > 0`; `txn_type IN ('CREDIT','DEBIT')`; `channel` enum; `is_bank_interest IN (0,1)` | BR-01 through BR-07, BR-12 |
| `ingestion_batches` | `batch_id` | None | `UNIQUE(file_name)`; non-negative accepted/rejected counts | Data validation, idempotency, repeat-processing guard |
| `working_calendar` | `cal_date` | None | `is_working_day IN (0,1)`; `day_type IN ('REGULAR','WEEKEND','HOLIDAY','WORKING_SATURDAY')` | BR-10, BR-11 (working-day SLA & working-Saturday edge case) |

**Design notes on `customers` and `transactions`:**
- **PEP family support (BR-06):** Including both `is_pep_family` (direct flag) and `related_pep_customer_id` (relational self-FK) accommodates whichever format Week 2 official sample files provide without requiring a schema break (`DEC-004`).
- **Bank interest exclusion (BR-05):** Including both `channel = 'INTEREST'` and an explicit `is_bank_interest` boolean flag lets ingestion normalize interest credits cleanly from either channel codes or narrative keywords so Karthik's dormancy rule has a single unambiguous filter (`is_bank_interest = 0`) (`DEC-010`).

### 3.2 Alert, Scoring & Case Tables (Persisted by Joshua — Alerts Produced by Karthik)

| Table | Primary Key | Foreign Keys | Key Constraints | Rules Supported |
| --- | --- | --- | --- | --- |
| `cases` | `case_id` | `customer_id -> customers(customer_id)` | `status` in 5-state enum; `priority IN ('NORMAL','PRIORITY')`; `suppression_bonus_applied BETWEEN 0 AND 20`; triggers block exit from `STR_FILED` and `CLOSED_NO_ACTION` | BR-09, BR-10, BR-11 |
| `alerts` | `alert_id` | `case_id -> cases`, `customer_id -> customers`, `merged_into_alert_id -> alerts` | `risk_multiplier IN (0.8, 1.0, 1.5)`; `suppression_bonus BETWEEN 0 AND 20`; `is_suppressed_merge` invariant enforces `merged_into_alert_id` presence | BR-08, BR-09, BR-11, BR-12 |
| `alert_rule_results` | `rule_result_id` | `alert_id -> alerts` (`ON DELETE CASCADE`) | `rule_code IN ('BR-02'..'BR-07')`; `raw_score >= 0` | BR-02 through BR-07, BR-12 |
| `alert_evidence` | `(alert_id, txn_id)` | `alert_id -> alerts` (`CASCADE`), `txn_id -> transactions` (`RESTRICT`) | `UNIQUE(alert_id, evidence_order)`; `evidence_order >= 1` | BR-12 (strict chronological evidence ordering) |
| `case_actions` | `action_id` | `case_id -> cases` | `from_status` & `to_status` in 5-state enum; `outcome IN ('APPLIED','REJECTED')` | BR-10 (audit trail of valid transitions and rejected attempts) |
| `sla_breaches` | `breach_id` | `case_id -> cases` | `breach_type IN ('REVIEW_SLA_BREACH','STR_FILING_SLA_BREACH')`; `working_days_overdue >= 1`; `UNIQUE(case_id, breach_type)` | BR-10, BR-11 |

**Why separate `alerts`, `alert_rule_results`, and `alert_evidence`?**
- Under **BR-12**, multiple rules (e.g., BR-02 structuring + BR-06 PEP + BR-07 expired KYC) can fire together in a single evaluation pass before multipliers and thresholds are applied. `alert_rule_results` preserves the exact per-rule score breakdown (3NF — no repeating columns or comma-packed JSON strings), while `alerts` stores the aggregated scoring pipeline (`base_score`, `pep_adder`, `kyc_adder`, `risk_multiplier`, `suppression_bonus`, `final_score`, `priority`).
- Under **BR-09**, when a repeat alert merges into an open case within 7 days, recording `is_suppressed_merge = 1` and `merged_into_alert_id` provides a complete audit trail while incrementing `cases.suppression_merge_count` and capping `cases.suppression_bonus_applied` at `20`.
- Under **BR-12**, `alert_evidence` enforces deduplication per `(alert_id, txn_id)` and explicit chronological ordering via `evidence_order` (assigned by sorting transactions on `(txn_timestamp ASC, txn_id ASC)`).

### 3.3 Regulatory Reporting Tables (Owner: Joshua)

| Table | Primary Key | Foreign Keys | Key Constraints | Rules Supported |
| --- | --- | --- | --- | --- |
| `ctr_records` | `ctr_id` | `account_id -> accounts`, `customer_id -> customers` | `total_cash_amount_paise > 100000000` (strictly `> Rs 10,00,000`); `trigger_type IN ('DAILY_CASH','MONTHLY_INTEGRALLY_CONNECTED')`; `UNIQUE(account_id, report_month, trigger_type, trigger_date)` | BR-01 |
| `ctr_transactions` | `(ctr_id, txn_id)` | `ctr_id -> ctr_records` (`CASCADE`), `txn_id -> transactions` (`RESTRICT`) | `UNIQUE(ctr_id, evidence_order)` | BR-01 (traceable contributing cash transactions) |
| `str_records` | `str_id` | `case_id -> cases` (`UNIQUE`), `customer_id -> customers` | `UNIQUE(case_id)` (max one STR per case); `filed_within_sla IN (0,1)`; `trg_prevent_str_record_delete` trigger enforces irreversibility | BR-11 |

---

## 4. Indexing Strategy (Aligned with Engine & Backend Queries)

| Index Name | Table & Columns | Primary Query Pattern Served |
| --- | --- | --- |
| `idx_accounts_customer_id` | `accounts(customer_id)` | Fetch all accounts belonging to a customer during customer-level AML evaluation |
| `idx_transactions_account_timestamp` | `transactions(account_id, txn_timestamp, txn_id)` | Rolling 30-day velocity (BR-03), 48-hour rapid movement (BR-04), 12-month dormancy scan (BR-05), chronological evidence sorting (BR-12) |
| `idx_transactions_txn_date` | `transactions(txn_date, account_id)` | Daily batch processing and calendar-month scans (BR-01) |
| `idx_transactions_account_date_channel` | `transactions(account_id, txn_date, channel, txn_type)` | Daily/monthly cash totals (BR-01 CTR) and 7-day cash deposit structuring (BR-02) |
| `idx_transactions_counterparty` | `transactions(counterparty_id, txn_timestamp)` | Matching inward/outward counterparty checks (BR-04) and optional shared-counterparty network |
| `idx_cases_customer_status` | `cases(customer_id, status)` | Lookup open case for BR-09 suppression merging |
| `idx_cases_status_due_dates` | `cases(status, review_due_date, str_due_date)` | Daily SLA breach sweep for overdue `OPEN` and `ESCALATED` cases (BR-10, BR-11) |
| `idx_alerts_customer_rule_date` | `alerts(customer_id, primary_rule_code, alert_date)` | 7-day same-customer, same-rule suppression history query (BR-09) |
| `idx_alerts_case_id` | `alerts(case_id, alert_date)` | Case register and alert aggregation views |
| `idx_alert_rule_results_alert_id` | `alert_rule_results(alert_id)` | Detailed rule score breakdown per alert |
| `idx_alert_evidence_order` | `alert_evidence(alert_id, evidence_order)` | Deterministic chronological retrieval of evidence transaction IDs (BR-12) |
| `idx_case_actions_case_id` | `case_actions(case_id, action_timestamp)` | Case audit timeline reconstruction (BR-10) |
| `idx_ctr_records_month_account` | `ctr_records(report_month, account_id, trigger_date)` | Monthly CTR output generation sorted deterministically by account and date (BR-01) |
| `idx_str_records_customer_dates` | `str_records(customer_id, priority_tag_start_date, priority_tag_end_date)` | Audit & verification of active 6-month `STR_FILED` priority windows (BR-11) |

---

## 5. Defense-in-Depth Triggers & Atomic Write Boundaries

### 5.1 Database Triggers
1. `trg_prevent_str_record_delete`: Aborts any `DELETE` on `str_records` (`BR-11: Filing cannot be reversed`).
2. `trg_prevent_str_case_status_change`: Aborts any `UPDATE` attempting to move a case out of `STR_FILED`.
3. `trg_prevent_closed_no_action_reopen`: Aborts any `UPDATE` attempting to reopen a `CLOSED_NO_ACTION` case (`BR-10`).

### 5.2 Atomic Transaction Units (Implemented in Week 2 & Week 3)
Related multi-table writes MUST execute inside a single SQLite transaction (`with conn:`) so partial writes roll back automatically on error:
- **Daily batch ingestion:** Insert valid transactions + record `ingestion_batches` summary (or roll back the batch on fatal corruption).
- **Alert & case persistence:** Create/update `cases` + insert `alerts` + insert `alert_rule_results` + insert `alert_evidence`.
- **Case state transition:** Update `cases` + insert `case_actions` + insert `sla_breaches` (if overdue).
- **STR filing (BR-11):** Update `cases.status = 'STR_FILED'` + insert `case_actions` + insert `str_records` + update `customers.str_filed_flag = 1` and `customers.str_priority_until = MAX(existing, new_end_date)` + log `sla_breaches` if filed after 7 working days.

---

## 6. Viva Preparation — Key Questions & Answers

- **Q: Why store money as `INTEGER` paise instead of `REAL` or `TEXT`?**
  - *A:* Binary floating-point (`REAL`) cannot represent base-10 fractions like `0.10` exactly and accumulates rounding drift across aggregations. `TEXT` loses native SQL numeric comparison and `SUM()` support. Storing integer paise (`1 INR = 100 paise`) guarantees 100% exact arithmetic in SQLite, fast integer comparisons (`amount_paise > 100000000`), and lossless conversion to Python `Decimal` for display.
- **Q: Why is `cases` linked to `customers` while `ctr_records` is linked to `accounts`?**
  - *A:* Because the specification separates monitoring scope from CTR reporting scope. Structuring across branches, PEP status, KYC expiry, alert suppression, and STR priority apply to the **customer** across all their accounts, whereas BR-01 defines CTR thresholds **per account** (daily and calendar-month cash > Rs 10 lakh).
- **Q: How does the schema prevent duplicate ingestion and preserve chronological evidence?**
  - *A:* `transactions.txn_id` is a `PRIMARY KEY` (blocking duplicate transaction IDs), `ingestion_batches.file_name` is `UNIQUE` (tracking already-processed files), and `alert_evidence` uses `PRIMARY KEY (alert_id, txn_id)` plus `UNIQUE (alert_id, evidence_order)` sorted by `(txn_timestamp ASC, txn_id ASC)`.
- **Q: Why add SQLite triggers when Python already validates case transitions?**
  - *A:* Defense in depth. Even if a bug, manual SQL script, or integration mistake attempts to revert an `STR_FILED` case or delete an `str_records` row, the database engine itself aborts the write, guaranteeing BR-11 irreversibility.
