# Backend Test Plan & Verification Matrix — AI-054 / PS-025

- **Author:** Joshua Zachary Jose (2462093)
- **Scope:** Unit, Persistence, Compliance & Integration Verification for Data Management, Working Calendar, BR-01 CTR, BR-10 Case/SLA, BR-11 STR, and Reporting Modules
- **Test Runner:** `pytest` (isolated SQLite `:memory:` / `tmp_path` databases per test)
- **Status:** Week 1 Plan (Unit tests implemented in Week 2 & Week 3; full dataset verification in Week 4)

---

## 1. Testing Strategy & Independence Principles

1. **Zero Dependency on Teammate's Engine for Backend Unit Tests:**
   - All Week 2 and Week 3 tests in `tests/test_data/`, `tests/test_cases/`, and `tests/test_reports/` run cleanly without importing `src/rules/` or `src/scoring/`.
   - Case management, suppression persistence, STR tagging, and CLI orchestration are tested against a deterministic `MockAMLEngine` implementing `AMLEngineProtocol` and returning synthetic `Alert` / `EvaluationResult` objects.
2. **Test Isolation & Clean Fixtures:**
   - Every database test initializes a fresh SQLite database from `database/schema.sql` with `PRAGMA foreign_keys = ON;`. No test depends on residual state from an earlier test or external files outside `tests/`.
3. **Strict Verification Integrity:**
   - Never hardcode customer-specific logic or modify expected-output files to pass tests.
   - Every test asserts exact integer paise (`int`), exact `Decimal` scores, explicit exception types, and deterministic row/evidence ordering.
4. **Honest Execution Reporting:**
   - Tests are only marked passing after actually running `pytest` and inspecting exit codes and test counts.

---

## 2. Test Suite Organization & Weekly Rollout

| Directory | Owner | Target Week | Scope |
| --- | --- | --- | --- |
| `tests/test_data/` | **Joshua** | Week 2 | Schema init, FK enforcement, triggers, customer/account registration, daily transaction ingestion, validation, duplicate handling, calendar import, historical/rolling-window/dormancy/suppression/STR-priority repository queries |
| `tests/test_reports/` | **Joshua** | Week 2 (CTR) & Week 3 (STR/Logs) | BR-01 daily & monthly CTR thresholds, due dates, STR output formatting, alert log, case register, deterministic byte-for-byte ordering |
| `tests/test_cases/` | **Joshua** | Week 3 | Case opening, BR-09 merge persistence & +20 cap, BR-10 5×5 transition matrix, invalid/terminal rejections, working-day SLA arithmetic, SLA breach logging, BR-11 STR atomic filing, irreversibility & 6-month priority expiry |
| `tests/test_rules/` | **Karthik** | Week 2–3 | BR-02..BR-07 detection rules, BR-08 weighting, BR-09 suppression logic, BR-12 precedence (owned by Karthik — preserved untouched by Joshua) |
| `tests/test_integration/` | **Joint** | Week 3–4 | End-to-end command-file pipeline integrating Joshua's backend with Karthik's AML engine; official dataset comparison against 40 days of visible expected outputs |

---

## 3. Mandatory Edge-Case Traceability Matrix

Every mandatory edge case from the assignment specification is mapped below with clear ownership across Joshua's backend and Karthik's engine:

| ID | Mandatory Edge Case | Primary Owner | Joshua Backend Verification Responsibility | Target File |
| --- | --- | --- | --- | --- |
| `EC-01A` | Cash deposit **exactly Rs 9,00,000** (`90000000` paise) | Karthik (BR-02) + Joshua (Ingestion) | Verify exact `Decimal -> int` ingestion stores `90000000` paise with zero float drift and returns accurately in 7-day cash query | `tests/test_data/test_ingestion.py` |
| `EC-01B` | Cash deposit **exactly Rs 10,00,000** (`100000000` paise) | **Joshua (BR-01)** | Verify daily & monthly CTR produce **0 CTRs** at `100000000` paise, trigger at `100000001` paise, and SQLite `CHECK` blocks `<= 100000000` | `tests/test_reports/test_ctr.py` |
| `EC-02` | Third structuring deposit at **day seven boundary** | Karthik (BR-02) + Joshua (Repo) | Verify `get_transactions_by_customer(cid, start, end)` returns exact inclusive boundary rows chronologically (`DEC-008`) | `tests/test_data/test_repository_queries.py` |
| `EC-03` | Outward transfer **exactly 48 hours after credit** | Karthik (BR-04) + Joshua (Repo) | Verify `get_transactions_by_timestamp_window(aid, credit_ts, credit_ts + 48h)` includes exact `+48:00:00` transfer and excludes `+48:00:01` | `tests/test_data/test_repository_queries.py` |
| `EC-04` | **Dormant account with only bank interest credits** | **Joshua (Ingestion/Repo)** + Karthik (BR-05) | Verify interest credits are tagged `is_bank_interest = 1`, excluded by `get_last_qualifying_transaction_before()`, and excluded when `include_bank_interest=False` | `tests/test_data/test_repository_queries.py` |
| `EC-05` | **LOW-risk weighted score exactly `50.0`** | Karthik (BR-08) + Shared Contract | Verify `Decimal("62.5") * Decimal("0.8") == Decimal("50.0")` persists and reloads as exact `Decimal("50.0")` in `alerts` & `cases` | `tests/test_cases/test_case_intake.py` |
| `EC-06` | **Same-rule alert exactly seven days after previous alert** | Karthik (BR-09) + **Joshua (Repo/Case)** | Verify `get_recent_alerts(cid, rule, d-7, d)` finds day-0 alert on day-7 (`DEC-008`), merges into open case, increments bonus `+5` capped at `+20` | `tests/test_cases/test_suppression_persistence.py` |
| `EC-07` | **PRIORITY case opened Friday when Saturday is a working day** | **Joshua (BR-10)** | Verify `add_working_days(friday, 1) == saturday` when `day_type='WORKING_SATURDAY'`, `is_working_day=1`; contrast with non-working Saturday -> Monday | `tests/test_cases/test_working_calendar_sla.py` |
| `EC-08` | **KYC expiry on transaction date** | Karthik (BR-07) + Joshua (Master Data) | Verify `Customer.kyc_expiry_date` stores exact ISO date and integration test confirms agreed inclusivity (`DEC-009`) | `tests/test_integration/test_edge_cases.py` |

---

## 4. Backend Data Integrity, Case, SLA & Reporting Test Cases

### 4.1 Data Management & Validation (`tests/test_data/`)
- **`DT-01` Schema & Constraints:** All 14 tables, 14 indexes, and 3 triggers initialize cleanly; `PRAGMA foreign_keys` is verified `1` on every connection.
- **`DT-02` Duplicate IDs:** Duplicate `customer_id`, duplicate `account_id`, and duplicate `txn_id` (both within one CSV and across two days) are rejected without corrupting existing records.
- **`DT-03` Unknown Accounts (FK Integrity):** Transaction referencing a non-existent `account_id` is rejected by validator and blocked by SQLite FK constraint.
- **`DT-04` Missing Fields & Invalid Types:** Missing mandatory columns, blank `customer_id`/`full_name`, invalid enums (`risk_rating='EXTREME'`), invalid amounts (`0`, `-100`, `"abc"`, `"100.123"`), and invalid timestamps (`"2025-02-29T10:00:00"`, `"not-a-date"`) produce structured `ValidationErrorRecord` items.
- **`DT-05` Empty & Malformed Files:** Header-only CSV yields clean `records_total=0`; missing required headers or corrupt encoding raises `ValidationError` with zero DB side effects.
- **`DT-06` PEP Family Self-FK Ordering:** Customer CSV where a PEP family member row appears *before* the primary PEP customer row still registers cleanly via two-pass ordering.
- **`DT-07` Repeat File Processing:** Re-ingesting an already-processed daily transaction filename is caught via `ingestion_batches` and inserts `0` duplicate transactions.
- **`DT-08` Transaction Rollback:** Simulated SQLite error mid-batch rolls back the entire transaction so neither `transactions` nor `ingestion_batches` contains partial writes.
- **`DT-09` Chronological Query Ordering:** Transactions ingested out of timestamp order are always returned sorted `(txn_timestamp ASC, txn_id ASC)`.

### 4.2 Case Lifecycle, Working Calendar, SLA & STR (`tests/test_cases/`)
- **`CS-01` Complete 5×5 Transition Matrix:** Every valid transition (`OPEN -> UNDER_REVIEW`, `UNDER_REVIEW -> ESCALATED`, `UNDER_REVIEW -> CLOSED_NO_ACTION`, `ESCALATED -> STR_FILED`, `ESCALATED -> CLOSED_NO_ACTION`) succeeds; all other 20 invalid transitions raise `InvalidCaseTransitionError` / `IrreversibleStateError`, keep `cases.status` unchanged, and log a `REJECTED` row in `case_actions`.
- **`CS-02` Terminal State Immutability (App + DB Trigger):** Attempting to reopen or modify `STR_FILED` or `CLOSED_NO_ACTION` fails in Python AND directly via raw SQLite `UPDATE`/`DELETE` triggers.
- **`CS-03` Working-Day Calendar Boundaries:**
  - Friday -> `WORKING_SATURDAY` (`PRIORITY`: +1 working day = Saturday; `NORMAL`: +2 working days = Monday).
  - Multi-day public holiday span (e.g., Fri -> Mon Republic Day -> Tue/Wed).
  - Month-end, year-end (`2026-12-31 -> 2027-01-01/02`), and leap-year (`2024-02-28 -> 2024-02-29 -> 2024-03-01`) boundaries.
  - Missing calendar entry raises `MissingCalendarDateError` explicitly.
- **`CS-04` SLA Breach Detection & Idempotency:**
  - Review started on due date -> 0 breaches; started 1 working day after due date -> `REVIEW_SLA_BREACH` (`working_days_overdue=1`).
  - STR filed on 7th working day after escalation -> `filed_within_sla=True`; filed on 8th working day -> STR still succeeds, `filed_within_sla=False`, `STR_FILING_SLA_BREACH` (`working_days_overdue=1`).
  - Running daily SLA sweep multiple times does not create duplicate breach rows (`UNIQUE (case_id, breach_type)`).
- **`CS-05` Suppression Merge Cap & Closed-Case Behavior:**
  - 5 sequential merges into an open case add `+5, +10, +15, +20, +20` (capped at `+20`), upgrading `NORMAL -> PRIORITY` when crossing `>= 70.0`.
  - Repeat alert after a case is already `CLOSED_NO_ACTION` or `STR_FILED` opens a brand-new case rather than mutating the closed case (`DEC-015`).
- **`CS-06` BR-11 STR Atomic Filing & 6-Month Priority Window:**
  - Filing STR atomically updates `str_records`, `cases`, `case_actions`, and `customers`. Simulated failure mid-transaction rolls back all four tables cleanly.
  - `get_str_priority_status(cid, eval_date)` returns `is_priority_active=True` on `filed_date` and on exact `str_priority_until`, and `False` on `str_priority_until + 1 day`.
  - Month-end clamping (`2026-08-31 + 6m -> 2027-02-28`; `2023-08-31 + 6m -> 2024-02-29`) and overlapping second STR (`max(existing, new)`) verified.

### 4.3 CTR & Compliance Reporting (`tests/test_reports/`)
- **`RP-01` Daily CTR Thresholds:** Single cash deposit `10,00,000` (no CTR), single cash deposit `10,00,001` (1 CTR), two same-day cash transactions `6,00,000 + 4,00,001` (1 CTR), non-cash `NEFT` `25,00,000` (no CTR).
- **`RP-02` Account-Level Isolation (BR-01):** Customer with two accounts (`ACC1` `6L` cash + `ACC2` `6L` cash on the same day) produces **0 CTRs** because neither account individually exceeds Rs 10 lakh.
- **`RP-03` Monthly Integrally Connected CTR & Month Boundaries:** Multi-day cash series within one month summing to `10,00,001` triggers monthly CTR; cash series split across `Jan 31` (`6L`) + `Feb 1` (`6L`) produces **0 CTRs**.
- **`RP-04` CTR Filing Due Date:** `2026-01 -> 2026-02-15`, `2026-02 -> 2026-03-15`, `2026-12 -> 2027-01-15` (year rollover).
- **`RP-05` Deterministic Output Reproducibility:** Running the full pipeline twice on fresh databases produces byte-for-byte identical `alerts.csv`, `case_register.csv`, `sla_breaches.csv`, `ctr_YYYY-MM.csv`, and `str_reports.csv` files, with chronological evidence IDs (BR-12).

---

## 5. Synthetic Test Data Blueprint (Pre-Week 2 Official Files)

Until official sample files arrive in Week 2, reusable pytest fixture builders under `tests/` will generate controlled synthetic scenarios:
- **Mini-Fixtures (Fast Unit Tests):** 3–6 customers covering `LOW`/`MEDIUM`/`HIGH` risk, direct PEP, listed PEP family, expired KYC, multi-account holder, and `STR_FILED` customer; 30-day working calendar with holidays and working Saturdays.
- **Scale Simulation Fixture (Week 3 Stress/Integration):** Synthetic generator mirroring the official dataset scale (40 customers, 60 daily files, ~1,500 transactions, 1 case-action file) to validate performance, deterministic sorting, and idempotency before official Week 4 regression runs.

---

## 6. Contribution to Combined Design Document (Week 4 PDF)

Joshua's Week 1 documentation maps cleanly to the backend half of the team's combined final design PDF (while Karthik contributes `docs/business_rules.md` and `docs/scoring_logic.md`):
1. System Overview & Module Ownership -> [docs/module_ownership.md](module_ownership.md)
2. Database Architecture, ER Diagram & Integrity Rules -> [docs/database_design.md](database_design.md) + [database/schema.sql](../database/schema.sql)
3. Backend Architecture, Ingestion & Validation -> [docs/backend_architecture.md](backend_architecture.md)
4. Input/Output File Contracts -> [docs/input_output_formats.md](input_output_formats.md)
5. Case Management, SLA, CTR & STR Design -> [docs/case_management_design.md](case_management_design.md)
6. Backend Test Plan & Edge-Case Matrix -> [docs/test_plan.md](test_plan.md)
7. Architectural Decisions & Resolved Ambiguities -> [docs/decision_log.md](decision_log.md)
