# Decision Log & Ambiguity Register — AI-054 / PS-025

- **Maintained By:** Joshua Zachary Jose (2462093) — shared with Karthik Rajeev (2462096)
- **Rule:** Never silently invent interpretations of ambiguous business rules or file formats. Every architectural decision and provisional interpretation is logged here, isolated cleanly in code, and tracked for instructor/sample-file confirmation in Week 2.

---

## Summary Index

| ID | Rule / Area | Topic | Status |
| --- | --- | --- | --- |
| `DEC-001` | Architecture / DB | Monetary representation (`INTEGER` paise) | ADOPTED (Internal Architecture) |
| `DEC-002` | Architecture / DB | Date & timestamp storage (ISO-8601 `TEXT`) | ADOPTED (Internal Architecture) |
| `DEC-003` | BR-08 / DB | Risk-weighted score precision (`Decimal` in Python, `NUMERIC` in SQLite) | ADOPTED (Internal Architecture) |
| `DEC-004` | BR-06 / DB | PEP family-member schema representation | PROVISIONAL (Pending Week 2 sample files) |
| `DEC-005` | BR-01 CTR | Definition of "integrally connected" monthly cash transactions | PROVISIONAL (Clarification needed) |
| `DEC-006` | BR-01 CTR | Daily CTR aggregation: deposits + withdrawals combined vs. separate | PROVISIONAL (Clarification needed) |
| `DEC-007` | I/O Contracts | Exact CSV/TXT input & output file formats, headers, and ID patterns | PROVISIONAL (Pending Week 2 sample files) |
| `DEC-008` | BR-02 & BR-09 | Rolling 7-day window & suppression boundary inclusivity + reference date | PROVISIONAL (Clarification needed) |
| `DEC-009` | BR-07 KYC | KYC expiry date inclusivity (`txn_date > kyc_expiry_date` vs `>=`) | PROVISIONAL (Clarification needed) |
| `DEC-010` | BR-05 Dormancy | Bank interest credit representation in transaction input files | PROVISIONAL (Pending Week 2 sample files) |
| `DEC-011` | BR-10 & BR-11 | Working-day calendar conventions & missing-date fallback behavior | PROVISIONAL (Pending Week 2 sample files) |
| `DEC-012` | BR-11 STR | Exact 6-month STR priority window calculation (calendar months vs. 180 days) | PROVISIONAL (Clarification needed) |
| `DEC-013` | BR-12 Scoring | Simultaneous multi-rule firing aggregation (single combined alert vs. per-rule alerts) | PROVISIONAL (Pending teammate & instructor alignment) |
| `DEC-014` | BR-02..BR-09 | Repeated daily evaluation of unchanged evidence window | PROVISIONAL (Pending teammate & instructor alignment) |
| `DEC-015` | BR-09 Suppression | Suppression score baseline, merge bonus (+5, cap +20), and closed-case behavior | PROVISIONAL (Clarification needed) |
| `DEC-016` | BR-01 CTR | CTR threshold boundary (`> Rs 10,00,000` strictly vs. `>=`) | CONFIRMED BY SPEC (Verify in tests) |

---

## Detailed Decisions

### DEC-001 — Monetary Representation in SQLite and Python
- **Rule / Area:** Database & Core Domain Models (All monetary rules BR-01 to BR-07)
- **Ambiguity:** Whether to store INR monetary amounts as SQLite `INTEGER` minor units (paise), `TEXT` decimal strings, or `REAL` floats.
- **Proposed Interpretation:** Store all currency amounts in SQLite as `INTEGER` paise (`1 INR = 100 paise`, column suffix `_paise`) and process them in Python using exact `int` (paise) or `decimal.Decimal` (rupees) at I/O boundaries. Never use `float` / `REAL`.
- **Alternatives:**
  1. `TEXT` decimal strings in SQLite — exact, but disables native SQL `SUM()` and numeric comparison (`>`).
  2. `REAL` in SQLite — violates project standard ("No floating-point arithmetic for money").
- **Rationale:** Integer minor units are standard BFSI practice, guarantee zero rounding error, support fast indexed SQL comparisons (e.g., `CHECK (total_cash_amount_paise > 100000000)`), and convert cleanly to `Decimal` for exact formatted output.
- **Confirmation Status:** `ADOPTED` (aligned with `PROJECT_CONTEXT.md` stack specification).
- **Testing Implications:** Test exact boundary amounts in paise: `Rs 9,00,000.00` (`90000000`), `Rs 9,99,999.00` (`99999900`), `Rs 10,00,000.00` (`100000000`), and `Rs 10,00,000.01` (`100000001`), plus fractional paise parsing/formatting.

### DEC-002 — Date and Timestamp Storage Format
- **Rule / Area:** Database Schema, BR-04 (48h window), BR-10/BR-11 (working days), BR-12 (chronological evidence)
- **Ambiguity:** Representation of dates and timestamps in SQLite (Unix epoch integers vs. ISO-8601 `TEXT`).
- **Proposed Interpretation:** Store dates as `YYYY-MM-DD` and timestamps as `YYYY-MM-DDTHH:MM:SS` (`TEXT`) in a single consistent timezone (local/UTC as specified by Week 2 sample files). Convert to `datetime.date` / `datetime.datetime` in Python domain models.
- **Alternatives:** Unix epoch integers — harder to inspect in SQLite during viva/debugging and requires calendar conversion for month boundaries.
- **Rationale:** ISO-8601 strings are human-readable, preserve exact chronological sort order lexicographically, and simplify date-based SQL queries (`txn_date`, `report_month = substr(txn_date, 1, 7)`).
- **Confirmation Status:** `ADOPTED` (exact input timestamp format to be verified against Week 2 sample files).
- **Testing Implications:** Test exact 48-hour timestamp deltas (e.g., `2026-01-10T14:30:00` to `2026-01-12T14:30:00`), midnight boundaries, month/year rollovers, and leap-year dates (`2024-02-29` / `2028-02-29`).

### DEC-003 — Risk-Weighted Score Precision
- **Rule / Area:** BR-08 (HIGH `x1.5`, MEDIUM `x1.0`, LOW `x0.8`), Mandatory Edge Case (`LOW-risk weighted score exactly 50.0`)
- **Ambiguity:** Binary floating-point multiplication by `0.8` can produce representation artifacts (e.g., `63 * 0.8 = 50.400000000000006`).
- **Proposed Interpretation:** Perform all score calculations in Python using `decimal.Decimal` (`Decimal('0.8')`, `Decimal('1.0')`, `Decimal('1.5')`). Persist scores in SQLite `NUMERIC` columns and parse back via `Decimal(str(value))`.
- **Alternatives:** Storing integer score tenths (`score_x10`) in SQLite — exact, slightly less intuitive when querying raw SQLite tables directly.
- **Rationale:** `Decimal` eliminates IEEE-754 threshold bugs (critical when comparing `final_score >= Decimal('50.0')` or `>= Decimal('70.0')`), while keeping SQLite tables readable during viva inspection.
- **Confirmation Status:** `ADOPTED` (coordinate with Karthik in `src/common/models.py`).
- **Testing Implications:** Explicitly test LOW-risk weighted score `== 50.0` (e.g., `62.5 * 0.8` or exact combination producing `50.0`), `49.9` (below threshold), and `70.0` (PRIORITY boundary).

### DEC-004 — PEP Family-Member Account Representation
- **Rule / Area:** BR-06 (Listed family-member accounts also receive PEP treatment)
- **Ambiguity:** How Week 2 official customer files encode listed PEP family members (boolean flag column, customer-ID link, or separate table).
- **Proposed Interpretation:** Store both `is_pep_family INTEGER` (0/1) and optional `related_pep_customer_id TEXT` (self-referencing FK to `customers`) on `customers`. Helper property `has_pep_treatment` returns `True` if `is_pep == 1` OR `is_pep_family == 1` OR `related_pep_customer_id is not None`.
- **Alternatives:** Separate `pep_family_links` table — adds join overhead if sample CSV only supplies a simple flag or single parent ID.
- **Rationale:** Supports either flat CSV flag or relational link cleanly without altering downstream AML rule code.
- **Confirmation Status:** `PROVISIONAL — Pending Week 2 sample files`.
- **Testing Implications:** Test direct PEP customer, listed family-member customer (non-PEP themselves), and non-PEP customer.

### DEC-005 — BR-01 Definition of "Integrally Connected" Monthly Cash Transactions
- **Rule / Area:** BR-01 (CTR)
- **Ambiguity:** BR-01 requires reporting *"series of integrally connected cash transactions totalling > Rs 10 lakh in a calendar month"*, but does not yet specify whether *all* cash transactions on an account within a calendar month are treated as integrally connected, or whether a subset criterion (e.g., same direction, minimum per-txn amount, specific narrative/branch pattern, or excluding transactions already captured by a daily CTR) applies.
- **Proposed Interpretation:** Provisionally aggregate all qualifying `CASH` transactions per `account_id` within each calendar month (`YYYY-MM`); if the monthly total exceeds `Rs 10,00,000` (`100000000` paise) and comprises 2+ transactions (a series), generate a `MONTHLY_INTEGRALLY_CONNECTED` CTR record (configurable flag to avoid double-reporting if already fully captured by a single daily CTR). Isolate this filter in a dedicated helper inside `src/reporting/ctr_report.py`.
- **Alternatives:**
  1. Treat every cash transaction in the calendar month (including single-day sums) as one monthly CTR per account.
  2. Require explicit grouping criteria (e.g., multiple cash deposits below Rs 10 lakh on distinct days within the month whose sum > Rs 10 lakh).
- **Rationale:** Isolating the monthly grouping predicate ensures we can match official expected outputs cleanly once Week 2 sample files and instructor clarification arrive.
- **Confirmation Status:** `PROVISIONAL — Seek clarification on assignment email thread & verify against Week 2 sample files`.
- **Testing Implications:** Test multi-day cash series summing to `Rs 10,00,000` (no CTR), `Rs 10,00,001` (CTR triggered), and month-boundary splits (e.g., Jan 31 + Feb 1 must NOT combine across months).

### DEC-006 — BR-01 Daily CTR Cash Direction Aggregation (Deposits vs. Withdrawals)
- **Rule / Area:** BR-01 (CTR)
- **Ambiguity:** Whether daily CTR (`> Rs 10 lakh in a day per account`) sums **both** cash deposits (`CREDIT`) and cash withdrawals (`DEBIT`) together, or evaluates cash credits and cash debits separately.
- **Proposed Interpretation:** Provisionally aggregate **all** `CASH` transactions (`CREDIT` + `DEBIT`) per `(account_id, txn_date)` because BR-01 states *"All cash transactions > Rs 10 lakh in a day per account"* (unlike BR-02 which specifically says *"cash deposits"*). Isolate direction filtering as a configurable parameter.
- **Alternatives:** Separate daily sums for cash deposits and cash withdrawals.
- **Rationale:** Literal reading of "All cash transactions" includes both cash deposits and cash withdrawals, matching standard PMLA/FIU-IND CTR concepts where cash deposits and withdrawals are aggregated (or flagged separately if expected output shows directional breakdown).
- **Confirmation Status:** `PROVISIONAL — Seek clarification & verify against Week 2 sample files`.
- **Testing Implications:** Test single cash deposit `> 10L`, multiple cash deposits summing `> 10L`, mixed deposit (`6L`) + withdrawal (`5L`) on the same day, and exact `10L` boundary.

### DEC-007 — Provisional Input and Output File Formats
- **Rule / Area:** CLI Command Runner, Ingestion, Reporting
- **Ambiguity:** Official sample files (40 customers, 60 daily files, 1,500 transactions, 1 case-action file, expected outputs) arrive in Week 2. Exact column names, delimiters, date formats, and deterministic ID prefixes (`ALT-...`, `CASE-...`, `CTR-...`, `STR-...`) are not yet published.
- **Proposed Interpretation:** Define clean, self-documented provisional CSV/command-file layouts in `docs/input_output_formats.md` and keep all file-parsing and formatting logic isolated in dedicated adapter modules (`transaction_ingestion.py`, `report_generator.py`) rather than leaking CSV column names into domain logic or SQL schema.
- **Alternatives:** Wait until Week 2 to define any I/O contracts (blocks Week 1 architecture and test planning).
- **Rationale:** Clean adapter isolation ensures Week 2 updates touch only parser/formatter mappings while core database, validation, case, and SLA logic remain stable.
- **Confirmation Status:** `PROVISIONAL — Update immediately upon Week 2 sample arrival`.
- **Testing Implications:** All Week 2–4 output tests will verify deterministic column order, row sort order, ID format, and exact byte/line comparison against visible expected outputs.

### DEC-008 — Rolling 7-Day Window & Suppression Boundary Inclusivity + Reference Date
- **Rule / Area:** BR-02 (Structuring rolling 7-day window) & BR-09 (7-day suppression window)
- **Ambiguity:**
  1. For a 7-day window ending on day `D`, is the window `[D - 6 days, D]` (7 inclusive calendar days) or `[D - 7 days, D]` (difference `<= 7 days`, 8 calendar days)?
  2. What is the reference date for BR-09 suppression: the prior alert's `alert_date` (creation/evaluation date) or the most recent merged alert date?
- **Proposed Interpretation:**
  - **BR-02 (rolling 7-day window):** Provisionally interpret 7-day span as `(txn_date_last - txn_date_first).days <= 6` (7 inclusive calendar days) OR `<= 7` (day-7 boundary edge case: *"Third structuring deposit at day seven boundary"* — note that "day 1 to day 7" is a delta of 6 days, whereas `day_diff == 7` is day 8 unless 0-indexed!). Flag specifically for clarification and parameterize window check cleanly in shared contract docs.
  - **BR-09 (same-rule alert within 7 days):** Mandatory edge case explicitly states *"Same-rule alert exactly seven days after previous alert"*, indicating `0 <= (new_alert_date - prior_alert_date).days <= 7` is the critical boundary to verify against expected alerts. Provisionally compare `new_alert_date` against the prior active alert's `alert_date` with `<= 7` days inclusive.
- **Alternatives:** Strict `< 7` days vs. `<= 7` days; sliding reference date (resetting 7-day timer on each merge) vs. original alert date.
- **Rationale:** Explicitly documenting both boundaries ensures Joshua's repository query (`get_recent_alerts(customer_id, rule_code, since_date, until_date)`) accepts explicit start/end dates from Karthik's engine, keeping date-boundary policy cleanly centralized and easy to adjust once confirmed.
- **Confirmation Status:** `PROVISIONAL — Seek clarification on assignment email thread & align with Karthik`.
- **Testing Implications:** Dedicated boundary unit tests for `delta = 6`, `delta = 7`, and `delta = 8` days for both BR-02 and BR-09.

### DEC-009 — BR-07 KYC Expiry Date Inclusivity
- **Rule / Area:** BR-07 (KYC expiry) & Mandatory Edge Case (`KYC expiry on transaction date`)
- **Ambiguity:** If `kyc_expiry_date == txn_date`, is KYC still valid through the end of its expiry day (`txn_date > kyc_expiry_date` means expired), or already expired on the expiry date (`txn_date >= kyc_expiry_date`)?
- **Proposed Interpretation:** Provisionally treat KYC as **valid on the expiry date** and expired strictly **after** (`txn_date > kyc_expiry_date`), matching standard banking/document validity conventions ("valid through YYYY-MM-DD").
- **Alternatives:** Treat `txn_date >= kyc_expiry_date` as expired.
- **Rationale:** Standard compliance practice considers a document expiring on date `D` to expire at end of day `D` (23:59:59). Must be confirmed against the official expected output for the mandatory edge case.
- **Confirmation Status:** `PROVISIONAL — Seek clarification & verify against mandatory edge case in Week 2`.
- **Testing Implications:** Test `txn_date == kyc_expiry_date - 1 day`, `txn_date == kyc_expiry_date`, and `txn_date == kyc_expiry_date + 1 day`.

### DEC-010 — BR-05 Bank Interest Credit Representation
- **Rule / Area:** BR-05 (Dormant reactivation — *"Explicitly handle bank interest credits"*)
- **Ambiguity:** How bank interest credits are identified in the daily transaction files (dedicated `channel = 'INTEREST'`, `txn_type`, specific `counterparty_id`, or `narrative` text like `"INTEREST CREDIT"`).
- **Proposed Interpretation:** Normalize at ingestion time into `transactions.is_bank_interest = 1` (and `channel = 'INTEREST'` if indicated). Any transaction with `is_bank_interest = 1` is excluded from "qualifying transactions" when measuring the 12-month dormancy gap and 30-day reactivation activity.
- **Alternatives:** Leave raw text parsing to Karthik's dormancy rule.
- **Rationale:** Normalizing once during Joshua's ingestion/validation layer guarantees consistent handling across all downstream rules and reports without duplicating string-matching logic.
- **Confirmation Status:** `PROVISIONAL — Pending Week 2 sample files`.
- **Testing Implications:** Test dormant account receiving quarterly bank interest credits for 12+ months followed by `> Rs 5 lakh` customer activity (must still trigger BR-05); also test interest credit alone never reactivates dormancy.

### DEC-011 — Working-Day Calendar Conventions & Missing Entries
- **Rule / Area:** BR-10 (Case SLA) & BR-11 (STR 7-working-day SLA)
- **Ambiguity:**
  1. What defines working days when the calendar input file has gaps or ends before a future SLA due date?
  2. How are Saturdays treated (Indian banking convention: 2nd & 4th Saturdays off, 1st/3rd/5th working, or fully driven by the provided calendar file)?
- **Proposed Interpretation:** The imported `working_calendar` table is the **sole authoritative source** of working days (explicitly supporting `WORKING_SATURDAY` for the mandatory edge case: *"PRIORITY case opened Friday when Saturday is a working day"* -> due Saturday!). If a required future date is missing from `working_calendar`, raise an explicit `MissingCalendarDateError` rather than silently guessing weekends/holidays.
- **Alternatives:** Fallback to Mon–Fri default when calendar rows are missing (risks silently violating Indian bank working-Saturday / holiday rules).
- **Rationale:** Explicit failure on missing calendar entries matches the mandatory test requirement (*"missing calendar entries"*) and avoids silent SLA deadline errors.
- **Confirmation Status:** `PROVISIONAL — Confirm calendar file format in Week 2`.
- **Testing Implications:** Test Friday-to-working-Saturday PRIORITY (+1 working day), Friday-to-non-working-Saturday NORMAL (+2 working days), multi-day public holidays, year-end/leap-year rollovers, and missing-calendar error handling.

### DEC-012 — BR-11 Six-Month STR Priority Window Calculation
- **Rule / Area:** BR-11 (STR filing tags customer `STR_FILED` and makes every future qualifying alert `PRIORITY` for six months)
- **Ambiguity:** Whether "six months" means **6 calendar months** (e.g., `2026-01-15` -> `2026-07-15`, clamping month-end like `2026-08-31` -> `2027-02-28`) or a fixed **180 days** (`filed_date + timedelta(days=180)`), and whether the end date is inclusive (`eval_date <= str_priority_until`).
- **Proposed Interpretation:** Provisionally use **6 exact calendar months** (using Python `calendar.monthrange` to clamp day-of-month safely across short months / leap years) with **inclusive** end date (`filed_date <= eval_date <= str_priority_until`). If a second STR is filed while a prior tag is active, extend `str_priority_until = max(existing_until, new_until)`.
- **Alternatives:** Fixed 180-day or 182/183-day offset; exclusive end date (`< str_priority_until`).
- **Rationale:** Standard library `calendar` is explicitly listed in the project stack (`PROJECT_CONTEXT.md`), strongly pointing to calendar-month arithmetic; isolating `add_months(date, 6)` makes switching to 180 days a one-line change if instructed otherwise.
- **Confirmation Status:** `PROVISIONAL — Seek clarification on assignment email thread`.
- **Testing Implications:** Test normal dates, month-end clamping (`Aug 31 + 6m -> Feb 28/29`), leap year (`2024-02-29`), exact boundary day (`eval_date == str_priority_until`), and `str_priority_until + 1 day`.

### DEC-013 — BR-12 Simultaneous Multi-Rule Firing Aggregation
- **Rule / Area:** BR-12 (Precedence: *"Compute all rule scores -> PEP and KYC adders -> risk multiplier -> suppression merge -> threshold"*)
- **Ambiguity:** When multiple independent detection rules (e.g., BR-02 Structuring AND BR-03 Velocity) fire for the same customer on the same processing day, are their scores summed into one combined alert per customer/day, or evaluated as separate per-rule alerts (each getting PEP/KYC adders and risk multiplier)?
- **Proposed Interpretation:** Provisionally design the database (`alerts` + `alert_rule_results`) and shared interfaces to support **both** models cleanly: an `Alert` carries `primary_rule_code` plus a list of `RuleResult` items (`rule_results`). Karthik's scoring engine determines whether multiple rules combine into one `Alert` or emit separate `Alert` objects; Joshua's repository persists whichever `Alert` list the engine returns without assuming one over the other.
- **Alternatives:** Force 1-to-1 rule-to-alert schema (would break if rules combine into one alert under BR-12).
- **Rationale:** Supporting `1 Alert -> N RuleResults` keeps the database and repository contract future-proof regardless of instructor clarification on multi-rule aggregation.
- **Confirmation Status:** `PROVISIONAL — Align with Karthik and seek instructor clarification`.
- **Testing Implications:** Test single-rule alert persistence and multi-rule combined alert persistence with chronological merged evidence.

### DEC-014 — Repeated Daily Evaluation of Unchanged Evidence
- **Rule / Area:** Daily Batch Processing & BR-02..BR-09
- **Ambiguity:** When daily transaction files are processed sequentially (Day 1..Day 60), a customer who triggered a rolling 7-day structuring rule on Day 10 still has those same 3 transactions inside the rolling 7-day window on Day 11 even if no new transactions occurred on Day 11. Should the engine evaluate only customers with new activity on Day `D`, or re-evaluate all customers and rely on evidence deduplication / suppression?
- **Proposed Interpretation:** Provisionally pass the active `evaluation_date` and list of customers who had new transactions ingested on `evaluation_date` (while exposing full customer/history queries in the repository in case Karthik's engine requires full-population scans). Also guard `ingestion_batches` against re-ingesting the same daily file twice.
- **Alternatives:** Re-evaluate every customer on every day and suppress unchanged evidence sets by comparing evidence transaction ID sets.
- **Rationale:** Evaluating customers with new daily activity avoids phantom re-alerts on quiet days while still letting BR-09 suppress genuine repeat triggers when new suspicious transactions arrive within 7 days.
- **Confirmation Status:** `PROVISIONAL — Align with Karthik and confirm against Week 2 expected alerts`.
- **Testing Implications:** Test quiet days after an alert day (no duplicate alert) and repeat ingestion of an already-processed daily transaction file (idempotent / rejected cleanly).

### DEC-015 — BR-09 Suppression Score Baseline & Closed-Case Behavior
- **Rule / Area:** BR-09 (Suppression) & BR-10 (Case Lifecycle)
- **Ambiguity:**
  1. When a suppressed repeat alert merges into an open case (`+5` per merge, capped at `+20`), is the `+5` added to the open case's existing `current_score` (after risk multiplier) or added before the risk multiplier / threshold check? BR-12 orders it as: `rule scores -> PEP/KYC adders -> risk multiplier -> suppression merge -> threshold`.
  2. Which case states count as an "open case" eligible for merging (`OPEN`, `UNDER_REVIEW`, `ESCALATED` vs. `OPEN` only), and what happens if the prior alert's case was already closed (`CLOSED_NO_ACTION` or `STR_FILED`) within 7 days?
- **Proposed Interpretation:**
  - **Open-case states:** Treat non-terminal states (`OPEN`, `UNDER_REVIEW`, `ESCALATED`) as open cases eligible for suppression merging; if the prior case is already terminal (`CLOSED_NO_ACTION` or `STR_FILED`), do **not** merge into the closed case — create a new alert and open a new case (respecting BR-11 `PRIORITY` if `STR_FILED`).
  - **Merge bonus:** Apply `+5` per merge (capped at `+20` cumulative on the case) **after** the risk multiplier per BR-12, updating `cases.current_score`, `cases.suppression_merge_count`, and `cases.suppression_bonus_applied`; if the updated case score crosses `>= 70`, upgrade `cases.priority` to `PRIORITY` (without moving an already-past deadline retroactively unless confirmed).
- **Alternatives:** Merge only into `status == 'OPEN'`; apply `+5` before risk multiplier.
- **Rationale:** Follows BR-12 step order literally and respects BR-10/BR-11 terminal-state immutability (a `STR_FILED` or `CLOSED_NO_ACTION` case cannot be mutated back open).
- **Confirmation Status:** `PROVISIONAL — Align with Karthik and seek instructor clarification`.
- **Testing Implications:** Test 1st through 5th merges (verifying `+5, +10, +15, +20, +20` cap), merge into `UNDER_REVIEW` case, and repeat alert after `CLOSED_NO_ACTION` / `STR_FILED` (must open a fresh case).

### DEC-016 — BR-01 CTR Strict Threshold Boundary (`> Rs 10,00,000`)
- **Rule / Area:** BR-01 (CTR) & Mandatory Edge Case (`Cash deposit exactly Rs 10,00,000`)
- **Ambiguity:** Boundary check for exactly Rs 10,00,000 cash in a day or month.
- **Proposed Interpretation:** Strictly greater than Rs 10,00,000 (`total_cash_amount_paise > 100000000`). Exactly `Rs 10,00,000` (`100000000` paise) does **not** trigger a CTR. Enforced in both Python CTR calculation and SQLite `CHECK (total_cash_amount_paise > 100000000)`.
- **Alternatives:** Inclusive `>= Rs 10,00,000` (contradicts explicit `>` in BR-01).
- **Rationale:** BR-01 explicitly uses `> Rs 10 lakh`, and the mandatory edge-case list explicitly highlights `Cash deposit exactly Rs 10,00,000`.
- **Confirmation Status:** `CONFIRMED BY SPEC` (still verify against Week 2 expected outputs).
- **Testing Implications:** Test `Rs 9,99,999.99` (no CTR), `Rs 10,00,000.00` (no CTR), and `Rs 10,00,000.01` / `Rs 10,00,001.00` (CTR triggered).
