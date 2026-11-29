# Provisional Input & Output Formats — AI-054 / PS-025

- **Author:** Joshua Zachary Jose (2462093)
- **Status:** Week 1 Provisional Specification (`DEC-007`)

> [!IMPORTANT]
> **PROVISIONAL ASSUMPTION NOTICE:** The official sample dataset (40 customers, 60 daily transaction files, ~1,500 transactions, 1 case-action file, and 40 days of visible expected outputs) arrives in **Week 2**. All column names, delimiters, command syntax, and ID prefixes below are **provisional assumptions** designed for Week 1 architecture and synthetic unit testing. All file-format adapters will be reconciled immediately against the official Week 2 files without altering the core domain models or SQLite schema.

---

## 1. General File Conventions (Provisional)

- **Encoding:** UTF-8 (strip optional UTF-8 BOM `utf-8-sig` safely on read).
- **Line Endings:** Accept both `\n` and `\r\n` on input; emit consistent `\n` on output (verify against Week 2 expected files).
- **Format:** Comma-separated values (`.csv`) with header row for tabular data; line-oriented command file (`.txt` or `.csv`) for execution instructions.
- **Dates:** ISO-8601 `YYYY-MM-DD`.
- **Timestamps:** ISO-8601 `YYYY-MM-DDTHH:MM:SS` (space separator `YYYY-MM-DD HH:MM:SS` normalized to `T` on ingestion if present).
- **Currency Formatting:** Plain numeric decimal strings in INR without commas or currency symbols (e.g., `950000.00`), parsed via `Decimal` into exact `int` paise (`95000000`).

---

## 2. Provisional Input Files

### 2.1 Customers File (`data/customers/customers.csv`)
| Column | Type | Required | Validation / Notes |
| --- | --- | --- | --- |
| `customer_id` | `str` | Yes | Unique primary identifier (e.g., `CUST001`) |
| `full_name` | `str` | Yes | Non-empty trimmed string |
| `risk_rating` | `enum` | Yes | `LOW`, `MEDIUM`, or `HIGH` (case-normalized) |
| `is_pep` | `bool` | Yes | `TRUE`/`FALSE`, `1`/`0`, or `YES`/`NO` |
| `is_pep_family` | `bool` | No (default `False`) | Listed family member flag (BR-06, `DEC-004`) |
| `related_pep_customer_id` | `str` | No | Optional FK to primary PEP `customer_id` |
| `kyc_expiry_date` | `date` | Yes | ISO `YYYY-MM-DD` (BR-07) |
| `expected_monthly_turnover` | `Decimal -> int paise` | Yes | `>= 0.00`, max 2 decimals (BR-03) |

**Provisional Sample:**
```csv
customer_id,full_name,risk_rating,is_pep,is_pep_family,related_pep_customer_id,kyc_expiry_date,expected_monthly_turnover
CUST001,Asha Rao,HIGH,TRUE,FALSE,,2027-03-31,500000.00
CUST002,Rohan Rao,MEDIUM,FALSE,TRUE,CUST001,2026-12-31,300000.00
CUST003,Vikram Nair,LOW,FALSE,FALSE,,2026-01-15,200000.00
```

### 2.2 Accounts File (`data/customers/accounts.csv`)
*(Note: If Week 2 official sample files combine customer + account fields in a single CSV, the Week 2 adapter will split each row cleanly into `Customer` and `Account` records.)*

| Column | Type | Required | Validation / Notes |
| --- | --- | --- | --- |
| `account_id` | `str` | Yes | Unique account identifier (e.g., `ACC001`) |
| `customer_id` | `str` | Yes | Must exist in `customers` |
| `account_type` | `str` | Yes | e.g., `SAVINGS`, `CURRENT`, `SALARY` |
| `branch_code` | `str` | Yes | Home branch code (e.g., `BR001`) |
| `open_date` | `date` | Yes | ISO `YYYY-MM-DD` (BR-03 `< 90 days` rule) |
| `status` | `enum` | No (default `ACTIVE`) | `ACTIVE`, `DORMANT`, `FROZEN`, `CLOSED` |
| `expected_monthly_turnover` | `Decimal -> int paise` | No | Optional account-level override |

**Provisional Sample:**
```csv
account_id,customer_id,account_type,branch_code,open_date,status,expected_monthly_turnover
ACC001,CUST001,CURRENT,BR001,2024-06-15,ACTIVE,
ACC002,CUST002,SAVINGS,BR002,2025-11-20,ACTIVE,
```

### 2.3 Daily Transaction File (`data/transactions/transactions_YYYY-MM-DD.csv`)
| Column | Type | Required | Validation / Notes |
| --- | --- | --- | --- |
| `txn_id` | `str` | Yes | Globally unique transaction ID |
| `account_id` | `str` | Yes | Must exist in `accounts` |
| `txn_timestamp` | `datetime` | Yes | ISO `YYYY-MM-DDTHH:MM:SS` |
| `amount` | `Decimal -> int paise` | Yes | Strictly `> 0.00`, max 2 decimals |
| `txn_type` | `enum` | Yes | `CREDIT` or `DEBIT` |
| `channel` | `enum` | Yes | `CASH`, `NEFT`, `RTGS`, `IMPS`, `UPI`, `CHEQUE`, `WIRE`, `INTERNAL`, `INTEREST`, `OTHER` |
| `branch_code` | `str` | No | Required for cash branch checks (BR-02 multi-branch) |
| `counterparty_id` | `str` | No | Used for BR-04 rapid movement matching counterparties |
| `counterparty_name` | `str` | No | Descriptive counterparty name |
| `narrative` | `str` | No | Remarks; inspected during interest normalization (`DEC-010`) |
| `is_bank_interest` | `bool` | No (default derived) | Explicit flag or derived when `channel == INTEREST` |

**Provisional Sample:**
```csv
txn_id,account_id,txn_timestamp,amount,txn_type,channel,branch_code,counterparty_id,counterparty_name,narrative,is_bank_interest
TXN0001,ACC001,2026-01-05T10:15:00,950000.00,CREDIT,CASH,BR001,,,Cash deposit,FALSE
TXN0002,ACC002,2026-01-05T23:59:00,1250.50,CREDIT,INTEREST,BR002,BANK_INT,Bank Interest,Quarterly savings interest,TRUE
```

### 2.4 Working-Day Calendar File (`data/calendar/working_calendar.csv`)
| Column | Type | Required | Validation / Notes |
| --- | --- | --- | --- |
| `cal_date` | `date` | Yes | Unique ISO `YYYY-MM-DD` |
| `is_working_day` | `bool` | Yes | `TRUE`/`1` or `FALSE`/`0` |
| `day_type` | `enum` | No (default `REGULAR`) | `REGULAR`, `WEEKEND`, `HOLIDAY`, `WORKING_SATURDAY` |
| `description` | `str` | No | Holiday or working-Saturday note |

**Provisional Sample:**
```csv
cal_date,is_working_day,day_type,description
2026-01-02,TRUE,REGULAR,Friday
2026-01-03,TRUE,WORKING_SATURDAY,1st Saturday working day
2026-01-04,FALSE,WEEKEND,Sunday
2026-01-26,FALSE,HOLIDAY,Republic Day
```

### 2.5 Case-Action / Command File (`data/commands/case_actions.csv` & `commands.txt`)
**Provisional Case Actions CSV (`case_actions.csv`):**
| Column | Type | Required | Validation / Notes |
| --- | --- | --- | --- |
| `action_date` | `date` | Yes | Business date of analyst action (`YYYY-MM-DD`) |
| `case_id` | `str` | Yes | Target existing case ID |
| `action` | `enum` | Yes | `START_REVIEW`, `ESCALATE`, `CLOSE_NO_ACTION`, `FILE_STR` (mapped to `CaseStatus`) |
| `actor` | `str` | No (default `ANALYST`) | Analyst/officer identifier |
| `remarks` | `str` | No (required for `FILE_STR`) | Investigation note / STR reason summary |

**Provisional Master Command File (`commands.txt`):**
```text
# Provisional line-oriented command format (comments start with #)
LOAD_CALENDAR data/calendar/working_calendar.csv
REGISTER_CUSTOMERS data/customers/customers.csv
REGISTER_ACCOUNTS data/customers/accounts.csv
PROCESS_DAY 2026-01-05 data/transactions/transactions_2026-01-05.csv
APPLY_CASE_ACTIONS data/commands/case_actions.csv
GENERATE_CTR 2026-01
EXPORT_REPORTS output/
```

---

## 3. Provisional Output Files (Deterministic Formats)

All outputs are written to `output/` with fixed column order and explicit deterministic sort keys so repeated runs produce byte-identical files.

### 3.1 Alert Log (`output/alerts.csv`)
- **Sort Key:** `(alert_date ASC, alert_id ASC)`
- **Evidence Serialization:** Pipe-delimited or comma-delimited chronological transaction IDs sorted by `(txn_timestamp ASC, txn_id ASC)` (BR-12).
- **Columns (Provisional):**
  `alert_id,case_id,customer_id,alert_date,primary_rule_code,triggered_rules,base_score,pep_adder,kyc_adder,risk_multiplier,suppression_bonus,final_score,priority,is_suppressed_merge,str_priority_override,evidence_txn_ids`

### 3.2 Case Register (`output/case_register.csv`)
- **Sort Key:** `(opened_date ASC, case_id ASC)`
- **Columns (Provisional):**
  `case_id,customer_id,status,priority,current_score,opened_date,review_due_date,review_started_date,escalated_date,str_due_date,closed_date,suppression_merge_count,suppression_bonus_applied`

### 3.3 SLA Breach Log (`output/sla_breaches.csv`)
- **Sort Key:** `(detected_date ASC, case_id ASC, breach_type ASC)`
- **Columns (Provisional):**
  `breach_id,case_id,customer_id,breach_type,due_date,detected_date,working_days_overdue`

### 3.4 Monthly CTR Report (`output/ctr_YYYY-MM.csv`)
- **Sort Key:** `(account_id ASC, trigger_type ASC, trigger_date ASC, ctr_id ASC)`
- **Columns (Provisional):**
  `ctr_id,report_month,filing_due_date,account_id,customer_id,trigger_type,trigger_date,total_cash_amount_inr,transaction_count,evidence_txn_ids`
- **Formatting:** `total_cash_amount_inr` formatted exactly from `total_cash_amount_paise` via `Decimal(paise) / Decimal(100)` with 2 decimal places (`1050000.00`).

### 3.5 STR Report (`output/str_reports.csv`)
- **Sort Key:** `(filed_date ASC, str_id ASC)`
- **Columns (Provisional):**
  `str_id,case_id,customer_id,escalation_date,due_date,filed_date,filed_within_sla,priority_tag_start_date,priority_tag_end_date,reason_summary`

---

## 4. Week 2 Reconciliation Checklist (When Official Sample Files Arrive)

1. Inspect actual headers, delimiters, date/timestamp formats, and enum strings across all 4 official input sets (customers, 60 daily files, calendar, case-action file).
2. Inspect the 40 days of visible expected alerts and any expected case/CTR/STR outputs for exact column names, ID numbering conventions, score decimal precision (e.g., `50.0` vs `50.00`), and evidence delimiter.
3. Update Section 2 & Section 3 of this document and change `DEC-007` status from `PROVISIONAL` to `CONFIRMED`.
4. Map official headers cleanly inside the Week 2 CSV adapters (`customer_manager.py`, `transaction_ingestion.py`, `working_calendar.py`) and Week 3 formatters (`report_generator.py`) without altering core database tables or shared domain models unless strictly required.
