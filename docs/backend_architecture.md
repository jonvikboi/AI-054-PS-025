# Backend Architecture — AI-054 / PS-025

- **Author:** Joshua Zachary Jose (2462093)
- **Scope:** Data Management, Persistence, Validation, Registration, Ingestion, Orchestration & Reporting Backbone
- **Status:** Week 1 Design Specification (Implementation scheduled for Week 2 & Week 3)

---

## 1. Architectural Overview

The backend is designed as a **layered, command-file driven modular monolith** using Python 3.10+ standard libraries and SQLite. There is no web server, GUI, or unnecessary external infrastructure. Every execution is deterministic: given the same input files and command sequence, the engine produces identical database state, IDs, and output files.

```mermaid
flowchart TD
    CMD["Command File / CLI Entry (src/main.py)"] --> ORCH["Pipeline Orchestrator"]

    subgraph JOSHUA_DATA["Data Management Layer (Week 2 — Joshua)"]
        VAL["Validator (validator.py)"]
        CUST["Customer & Account Manager (customer_manager.py)"]
        ING["Transaction Ingestion (transaction_ingestion.py)"]
        DB["SQLite Connection & Init (database.py)"]
        REPO["SQLite Repository (repository.py)"]
    end

    subgraph KARTHIK_ENGINE["AML Detection & Scoring Engine (Karthik)"]
        RULES["Detection Rules BR-02..BR-07 (src/rules/)"]
        SCORE["Scoring, Suppression & Precedence BR-08, BR-09, BR-12 (src/scoring/)"]
    end

    subgraph JOSHUA_CASES["Case Management & Reporting Layer (Week 3 — Joshua)"]
        CAL["Working Calendar (working_calendar.py)"]
        SLA["SLA Manager (sla_manager.py)"]
        CASE["Case & STR Manager (case_manager.py)"]
        CTR["CTR Calculator BR-01 (ctr_report.py)"]
        STR["STR Report Builder BR-11 (str_report.py)"]
        GEN["Deterministic Report Generator (report_generator.py)"]
    end

    ORCH --> CUST
    ORCH --> ING
    ORCH --> CAL
    CUST --> VAL
    ING --> VAL
    VAL --> REPO
    REPO --> DB
    DB --> SQLITE[("SQLite DB")]

    ORCH --> SCORE
    SCORE --> RULES
    SCORE -- "AMLReadRepository (Read-Only)" --> REPO
    SCORE -- "EvaluationResult" --> CASE

    ORCH --> CASE
    CASE --> SLA
    SLA --> CAL
    CASE --> REPO

    ORCH --> CTR
    ORCH --> STR
    ORCH --> GEN
    CTR --> REPO
    STR --> REPO
    GEN --> REPO
    GEN --> OUT["Deterministic Output Files (output/)"]
```

---

## 2. Layer Responsibilities & Separation of Concerns

1. **Orchestration Layer (`src/main.py` — Week 3):**
   - Parses CLI arguments (`--db`, `--commands`, `--data-dir`, `--output-dir` using `pathlib.Path`, zero hardcoded absolute paths).
   - Executes commands sequentially in strict business-date order.
   - Injects `SQLiteRepository` (`AMLReadRepository`) into Karthik's `AMLEngineProtocol` (or a mock engine during standalone backend testing).
2. **Validation & Adapter Layer (`validator.py`, `customer_manager.py`, `transaction_ingestion.py` — Week 2):**
   - Isolates CSV/file parsing from domain models and SQLite persistence.
   - Converts rupee strings (`"900000.00"` or `"900000"`) into exact `int` paise (`90000000`) via `decimal.Decimal` — never using `float()`.
   - Validates every required field, data type, enum value, date/timestamp format, range constraint, and referential key before database writes.
3. **Persistence Layer (`database.py`, `repository.py` — Week 2):**
   - Sole component allowed to execute SQLite queries (`AMLWriteRepository` + `AMLReadRepository`).
   - Executes `PRAGMA foreign_keys = ON;` on every connection.
   - Uses parameterized SQL (`?` placeholders) exclusively — zero string interpolation in SQL.
   - Wraps multi-row and multi-table mutations inside atomic `with conn:` transactions with automatic rollback on failure.
4. **Domain Service Layer (`working_calendar.py`, `sla_manager.py`, `case_manager.py`, `ctr_report.py`, `str_report.py` — Week 2/3):**
   - Pure, testable compliance logic operating on frozen domain dataclasses (`src/common/models.py`).
5. **Reporting Layer (`report_generator.py` — Week 3):**
   - Queries persisted records in explicit deterministic sort order and formats exact output files (`alerts`, `case_register`, `sla_breaches`, monthly `CTR`, `STR`).

---

## 3. Customer & Account Registration Design (`customer_manager.py`)

### Registration Workflow
1. **File Pre-Checks:** Verify file exists, is UTF-8 readable, is not empty, and contains all required headers.
2. **Idempotency Check:** Check `ingestion_batches` to prevent unintended duplicate batch processing (or handle per-row duplicate IDs explicitly).
3. **Two-Pass Registration Order (Referential Integrity):**
   - **Pass 1 — Customers:** Validate each customer row (`customer_id`, `full_name`, `risk_rating`, `kyc_expiry_date`, `expected_monthly_turnover`, `is_pep`, `is_pep_family`, `related_pep_customer_id`).
     - *Self-FK ordering note (BR-06):* If a customer references `related_pep_customer_id`, either insert non-linked / primary PEP customers first or insert `customers` with `related_pep_customer_id` validated against the full batch set so parent PEP rows always exist before dependent family rows!
   - **Pass 2 — Accounts:** Validate each account row (`account_id`, `customer_id`, `account_type`, `branch_code`, `open_date`, `status`), verifying `customer_id` exists in `customers`.
4. **Error & Duplicate Handling:**
   - Duplicate `customer_id` or `account_id`: rejected explicitly as a `ValidationErrorRecord` (or `DuplicateRecordError` in single-record API) — never silently overwritten.
   - Missing required fields, invalid `risk_rating`, negative turnover, or invalid ISO date: recorded in `IngestionSummary.errors` with exact `(source_file, row_number, field_name, message)`.
   - Valid records are committed atomically within a SQLite transaction; malformed files (missing headers, unreadable encoding, structural CSV corruption) trigger full batch rollback.

---

## 4. Daily Transaction Ingestion & Validation Pipeline (`transaction_ingestion.py` & `validator.py`)

Daily processing assumes up to 60 sequential daily transaction files (~1,500 transactions total in the official dataset).

```mermaid
flowchart LR
    F["Daily CSV File"] --> P1["1. File & Header Check"]
    P1 --> P2["2. Duplicate File Check (ingestion_batches)"]
    P2 --> P3["3. Row Parsing & Exact Money/Date Conversion"]
    P3 --> P4["4. Domain & FK Validation (Account Exists, Unique txn_id)"]
    P4 --> P5["5. Bank Interest Normalization (BR-05)"]
    P5 --> P6["6. Atomic SQLite Insert + Batch Audit Record"]
```

### Detailed Validation Rules (`validator.py`)
| Validation Category | Rule Enforced | Failure Behavior |
| --- | --- | --- |
| **File-level** | File exists, readable UTF-8, header row present with mandatory columns | Raise `ValidationError`; zero DB changes |
| **Empty data file** | Header present, 0 data rows | Valid empty day: record `records_total=0` in `ingestion_batches`; return clean empty summary |
| **Repeat file** | `file_name` already exists in `ingestion_batches` | Reject / skip idempotently (`DuplicateRecordError` or structured warning) — zero duplicate rows inserted |
| **Required fields** | `txn_id`, `account_id`, `txn_timestamp`, `amount`, `txn_type`, `channel` non-empty | Reject row; log `ValidationErrorRecord` |
| **Monetary parsing** | Parse via `Decimal(raw_amount)`; must be finite, `> 0`, at most 2 decimal places (`* 100` exact `int` paise) | Reject row on `<= 0`, `NaN`, non-numeric, or `> 2` fractional digits |
| **Timestamp & date** | Valid ISO-8601 timestamp (including leap-year check); derive `txn_date = txn_timestamp.date()` | Reject row on invalid date (e.g., `2025-02-29`) or unparseable timestamp |
| **Enum membership** | `txn_type` in `{CREDIT, DEBIT}`; `channel` in `TransactionChannel` | Reject row on unknown enum value |
| **Referential integrity** | `account_id` must exist in `accounts` | Reject row (`unknown account`) before insert; also guarded by SQLite FK |
| **Duplicate `txn_id`** | `txn_id` must not already exist in DB or earlier in the same CSV file | Reject duplicate row; preserve original immutable transaction |
| **Bank interest flag (BR-05)** | Set `is_bank_interest = True` when `channel == INTEREST` or designated interest marker/narrative matches (`DEC-010`) | Normalized consistently so Karthik's dormancy rule checks one boolean field |

### Atomic Rollback Policy
- **Row-level validation errors:** Isolated cleanly in `ValidationErrorRecord`; valid rows in a partial-error batch are committed atomically alongside `ingestion_batches` counts (`records_total`, `records_accepted`, `records_rejected`) — or, if strict all-or-nothing mode is specified by Week 2 instructions, rolling back the entire batch is a single flag toggle on the transaction wrapper.
- **Database / I/O exceptions:** Any `sqlite3.Error` during persistence triggers immediate `ROLLBACK` so `transactions` and `ingestion_batches` never drift out of sync.

---

## 5. Historical Queries Supporting Karthik's AML Engine

`src/data_management/repository.py` implements `AMLReadRepository` so Karthik's rules never write raw SQL:

| Repository Method | Consumers (Rules) | Ordering & Boundary Guarantee |
| --- | --- | --- |
| `get_customer` / `get_accounts_by_customer` | BR-02..BR-08, BR-11 | Deterministic `account_id ASC`; exposes `Customer.has_pep_treatment`, `kyc_expiry_date`, `risk_rating`, `Account.open_date` |
| `get_transactions_by_customer(cid, start, end, include_bank_interest)` | BR-02 (7d cash), BR-03 (30d credits), BR-05 (30d activity) | Inclusive `[start, end]`; sorted `(txn_timestamp ASC, txn_id ASC)` |
| `get_transactions_by_timestamp_window(aid, start_ts, end_ts)` | BR-04 (exact 48-hour rapid movement) | Inclusive `[start_ts, end_ts]` timestamp comparison; sorted `(txn_timestamp ASC, txn_id ASC)` |
| `get_last_qualifying_transaction_before(aid, before_date)` | BR-05 (12-month dormancy) | Filters `is_bank_interest = 0` and `txn_date < before_date`; returns latest by `(txn_timestamp DESC, txn_id DESC)` |
| `get_recent_alerts(cid, rule_code, since_date, until_date)` | BR-09 (7-day suppression) | Inclusive `[since_date, until_date]`; sorted `(alert_date ASC, alert_id ASC)` |
| `get_open_cases_for_customer(cid)` | BR-09 (open-case merge target) | Returns `status IN ('OPEN', 'UNDER_REVIEW', 'ESCALATED')` sorted `(opened_date ASC, case_id ASC)` |
| `get_str_priority_status(cid, as_of_date)` | BR-11 (6-month PRIORITY override) | Active when `str_filed_flag == 1` and `as_of_date <= str_priority_until` (`DEC-012`) |

---

## 6. Determinism & Reproducibility Rules

Because final evaluation compares generated output files **exactly** against expected output files:
1. **Deterministic IDs:** Never use `uuid4()` or wall-clock timestamps inside primary IDs (`case_id`, `alert_id`, `ctr_id`, `str_id`). Use deterministic sequential counters per prefix/period (exact pattern finalized in Week 2 against official expected outputs).
2. **Deterministic Iteration Order:** Always process daily files in sorted filename/date order, customers in `customer_id ASC` order, and evidence transactions in `(txn_timestamp ASC, txn_id ASC)` order.
3. **Zero Implicit Wall-Clock Dependencies:** All business dates (`opened_date`, `alert_date`, `action_date`, `filed_date`, `eval_date`) come from the input data / command file — never `date.today()`.
4. **No Floating-Point Drift:** Exact `int` paise for money and `Decimal` for risk-weighted scores throughout ingestion, persistence, scoring boundaries, and formatted output.
