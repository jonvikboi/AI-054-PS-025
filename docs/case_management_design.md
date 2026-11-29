# Case Management, SLA, CTR & STR Design — AI-054 / PS-025

- **Author:** Joshua Zachary Jose (2462093)
- **Rules Covered:** BR-01 (CTR), BR-09 (Case-side Suppression Persistence), BR-10 (Case State Machine & Working-Day SLA), BR-11 (STR Filing, Irreversibility & 6-Month Priority Tagging)
- **Target Modules:** `src/case_management/{working_calendar,sla_manager,case_manager}.py`, `src/reporting/{ctr_report,str_report}.py`
- **Status:** Week 1 Design Specification (CTR implemented in Week 2; Case/SLA/STR implemented in Week 3)

---

## 1. BR-10 Case Lifecycle & State Machine

An AML investigation case is created at the **customer level** whenever a qualifying alert (`final_score >= 50.0`) arrives and no eligible open case absorbs it via BR-09 suppression.

### 1.1 State Machine Diagram

```mermaid
stateDiagram-v2
    [*] --> OPEN : Qualifying Alert Created (Score >= 50)

    OPEN --> UNDER_REVIEW : START_REVIEW\n(SLA: 2 working days NORMAL,\n1 working day PRIORITY)
    UNDER_REVIEW --> ESCALATED : ESCALATE\n(Sets STR due date = +7 working days)
    UNDER_REVIEW --> CLOSED_NO_ACTION : CLOSE_NO_ACTION\n(Terminal)

    ESCALATED --> STR_FILED : FILE_STR\n(SLA: 7 working days from escalation;\nIrreversible + 6-month PRIORITY tag)
    ESCALATED --> CLOSED_NO_ACTION : CLOSE_NO_ACTION\n(Terminal)

    STR_FILED --> [*]
    CLOSED_NO_ACTION --> [*]
```

### 1.2 Complete Transition Matrix (5 × 5)

Any transition not marked **ALLOWED** MUST be rejected with `InvalidCaseTransitionError` (or `IrreversibleStateError` when originating from `STR_FILED` / `CLOSED_NO_ACTION`), leaving `cases.status` unchanged and recording a `REJECTED` audit row in `case_actions`.

| From \ To | `OPEN` | `UNDER_REVIEW` | `ESCALATED` | `STR_FILED` | `CLOSED_NO_ACTION` |
| --- | --- | --- | --- | --- | --- |
| **`OPEN`** | REJECT (no-op) | **ALLOWED** | REJECT (must review first) | REJECT (must escalate first) | REJECT (must review first) |
| **`UNDER_REVIEW`** | REJECT (no backward) | REJECT (no-op) | **ALLOWED** | REJECT (must escalate first) | **ALLOWED** |
| **`ESCALATED`** | REJECT (no backward) | REJECT (no backward) | REJECT (no-op) | **ALLOWED** (via `file_str`) | **ALLOWED** |
| **`STR_FILED`** | REJECT (`Irreversible`) | REJECT (`Irreversible`) | REJECT (`Irreversible`) | REJECT (`Irreversible`) | REJECT (`Irreversible`) |
| **`CLOSED_NO_ACTION`** | REJECT (`Terminal`) | REJECT (`Terminal`) | REJECT (`Terminal`) | REJECT (`Terminal`) | REJECT (`Terminal`) |

### 1.3 Alert-to-Case Intake & BR-09 Suppression Merge Persistence

When Karthik's AML engine returns an `Alert` inside `EvaluationResult`, `case_manager.process_alert(alert, processing_date)` handles two paths atomically:

1. **New Top-Level Alert (`alert.is_suppressed_merge == False`):**
   - Determine effective priority:
     - `PRIORITY` if `alert.final_score >= Decimal("70.0")` **OR** `alert.str_priority_override` is `True` (customer has an active 6-month BR-11 `STR_FILED` tag on `processing_date`).
     - Otherwise `NORMAL`.
   - Compute `review_due_date`:
     - `add_working_days(opened_date, 1)` for `PRIORITY`.
     - `add_working_days(opened_date, 2)` for `NORMAL`.
   - Atomically insert `cases`, `alerts`, `alert_rule_results`, and chronologically ordered `alert_evidence`.
2. **Suppressed Repeat Alert (`alert.is_suppressed_merge == True`):**
   - Locate the target open case (`status IN ('OPEN', 'UNDER_REVIEW', 'ESCALATED')`, `DEC-015`).
   - If the prior alert's case has already reached a terminal state (`CLOSED_NO_ACTION` or `STR_FILED`), **never reopen or mutate it** — open a new case instead (`DEC-015`).
   - Otherwise, atomically:
     - Persist the merged `alerts` row with `is_suppressed_merge = 1`, `merged_into_alert_id`, and the open `case_id`, plus its `alert_rule_results` and chronological `alert_evidence`.
     - Increment `cases.suppression_merge_count += 1`.
     - Compute incremental bonus: `delta = min(5, 20 - cases.suppression_bonus_applied)` (enforcing the BR-09 `+5` per merge, `+20` cap).
     - Update `cases.suppression_bonus_applied += delta` and `cases.current_score += Decimal(delta)`.
     - If `cases.current_score >= Decimal("70.0")` and `cases.priority == 'NORMAL'`, upgrade `cases.priority = 'PRIORITY'`.

---

## 2. Working-Day Calendar & SLA Engine (`working_calendar.py` & `sla_manager.py`)

### 2.1 Calendar Authority (`DEC-011`)
- All working-day calculations read exclusively from the imported `working_calendar` table (`cal_date`, `is_working_day`, `day_type`).
- `day_type = 'WORKING_SATURDAY'` with `is_working_day = 1` explicitly supports Indian bank working Saturdays.
- If a date required to advance a deadline or compute overdue days is absent from `working_calendar`, raise `MissingCalendarDateError` immediately rather than silently assuming Mon–Fri.

### 2.2 Working-Day Arithmetic Algorithms
- **`add_working_days(start_date: date, n: int) -> date`** (for `n >= 1`):
  1. Initialize `current = start_date`, `counted = 0`.
  2. While `counted < n`:
     - `current = current + timedelta(days=1)`
     - Look up `current` in `working_calendar` (raise `MissingCalendarDateError` if missing).
     - If `is_working_day`: `counted += 1`.
  3. Return `current`.
- **`count_working_days_between(start_date: date, end_date: date) -> int`**:
  - If `end_date <= start_date`, return `0`.
  - Count every calendar day `d` in `(start_date, end_date]` where `is_working_day(d)` is `True` (raising `MissingCalendarDateError` on missing entries).

### 2.3 Mandatory Edge Case Walkthrough — Working Saturday
> **Edge Case:** *PRIORITY case opened Friday when Saturday is a working day.*

| Scenario | Opened Date | Priority | SLA Days | Saturday Status | Next Day Checks | Computed `review_due_date` |
| --- | --- | --- | --- | --- | --- | --- |
| **Mandatory Edge Case** | `2026-01-02` (Fri) | `PRIORITY` | `1` working day | `WORKING_SATURDAY` (`is_working_day=1`) | `2026-01-03` is working -> `counted=1` | **`2026-01-03` (Sat)** |
| Standard Weekend | `2026-01-09` (Fri) | `PRIORITY` | `1` working day | `WEEKEND` (`is_working_day=0`) | Skip Sat (`01-10`), skip Sun (`01-11`), Mon (`01-12`) -> `counted=1` | **`2026-01-12` (Mon)** |
| Normal Case + Working Sat | `2026-01-02` (Fri) | `NORMAL` | `2` working days | `WORKING_SATURDAY` (`is_working_day=1`) | Sat (`01-03`, 1), skip Sun (`01-04`), Mon (`01-05`, 2) | **`2026-01-05` (Mon)** |
| Holiday Mid-Window | `2026-01-23` (Fri) | `NORMAL` | `2` working days | `WEEKEND`; `2026-01-26` (Mon) `HOLIDAY` | Skip Sat, Sun, Mon (Republic Day); Tue (`01-27`, 1), Wed (`01-28`, 2) | **`2026-01-28` (Wed)** |

### 2.4 SLA Breach Detection Rules
Two distinct SLA checkpoints are monitored on both **action execution** and **daily end-of-day SLA sweeps**:

1. **Review SLA (`REVIEW_SLA_BREACH`):**
   - Applies to cases in `OPEN` state (and checked when transitioning `OPEN -> UNDER_REVIEW`).
   - Breached when `check_date > case.review_due_date` (or `action_date > case.review_due_date`).
   - `working_days_overdue = count_working_days_between(case.review_due_date, detected_date)` (guaranteed `>= 1`).
2. **STR Filing SLA (`STR_FILING_SLA_BREACH`):**
   - Applies to cases in `ESCALATED` state (and checked when transitioning `ESCALATED -> STR_FILED`).
   - `str_due_date` is set at escalation time as `add_working_days(escalated_date, 7)`.
   - Breached when `check_date > case.str_due_date` (or `filed_date > case.str_due_date`).
   - `working_days_overdue = count_working_days_between(case.str_due_date, detected_date)`.
3. **Idempotent Breach Logging:** `sla_breaches` enforces `UNIQUE (case_id, breach_type)` so repeated daily SLA sweeps never duplicate an already-logged breach for the same case and checkpoint.

---

## 3. BR-11 STR Filing, Irreversibility & Six-Month Priority Tagging

### 3.1 Preconditions
1. `case_id` exists in `cases`.
2. `case.status == CaseStatus.ESCALATED` (cannot file STR directly from `OPEN`, `UNDER_REVIEW`, `CLOSED_NO_ACTION`, or an already `STR_FILED` case).
3. `reason_summary` is non-empty.
4. No existing row in `str_records` for `case_id`.

### 3.2 Atomic Filing Transaction (`case_manager.file_str`)
Executed inside a **single SQLite transaction** (`with conn:` — all succeed or all roll back):
1. Evaluate SLA compliance: `filed_within_sla = (filed_date <= case.str_due_date)`.
2. Calculate 6-month priority window (`DEC-012`):
   - `priority_tag_start_date = filed_date`
   - `priority_tag_end_date = add_calendar_months(filed_date, 6)` using `calendar.monthrange` to clamp day-of-month safely across short months and leap years (e.g., `2026-08-31` -> `2027-02-28`, `2023-08-31` -> `2024-02-29`).
3. Generate deterministic `str_id` and insert into `str_records`.
4. Update `cases`: `status = 'STR_FILED'`, `closed_date = filed_date`, `updated_at`.
5. Insert `APPLIED` audit entry (`ESCALATED -> STR_FILED`) into `case_actions`.
6. If `not filed_within_sla`, log `STR_FILING_SLA_BREACH` in `sla_breaches`.
7. Update `customers`: set `str_filed_flag = 1` and `str_priority_until = max(existing_str_priority_until, priority_tag_end_date)` so a second STR never shortens an existing longer priority period.

### 3.3 Irreversibility & Engine Priority Contract
- **Double enforcement of irreversibility:**
  - *Application layer:* `VALID_CASE_TRANSITIONS[CaseStatus.STR_FILED]` is empty; any transition request raises `IrreversibleStateError` and logs a `REJECTED` row in `case_actions`.
  - *Database layer:* Triggers `trg_prevent_str_case_status_change` and `trg_prevent_str_record_delete` abort any SQL `UPDATE`/`DELETE` attempting to undo an STR.
- **Engine-facing priority check:** Whenever Karthik's AML engine evaluates a customer on `eval_date`, it queries `repository.get_str_priority_status(customer_id, eval_date)`:
  - Active iff `customer.str_filed_flag is True` AND `eval_date <= customer.str_priority_until`.
  - When active, **every qualifying alert** (`final_score >= 50.0`) receives `priority = AlertPriority.PRIORITY` and `str_priority_override = True` (reducing its BR-10 review SLA from 2 working days to 1 working day!).
  - On `eval_date == str_priority_until + 1 day`, `is_priority_active` becomes `False` and normal priority thresholds (`>= 70.0`) resume.

---

## 4. BR-01 Cash Transaction Report (CTR) Design (`ctr_report.py`)

### 4.1 Scope & Threshold Rule
- **Reporting Unit:** Strictly **account-level** (`account_id`), even if a customer owns multiple accounts.
- **Threshold (`DEC-016`):** Strictly greater than `Rs 10,00,000` (`total_cash_amount_paise > 100_000_000`). A total of **exact `Rs 10,00,000.00`** (`100_000_000` paise) MUST NOT generate a CTR.
- **Eligible Transactions:** `channel == TransactionChannel.CASH` (provisionally combining `CREDIT` and `DEBIT` cash transactions per `DEC-006`; isolated in a single filter function so directional separation is a one-line toggle if Week 2 clarification differs).

### 4.2 Dual Trigger Logic
1. **Daily Cash Trigger (`CTRTriggerType.DAILY_CASH`):**
   - For each `(account_id, txn_date)` within the target `report_month` (`YYYY-MM`):
     - Collect all `CASH` transactions sorted chronologically by `(txn_timestamp ASC, txn_id ASC)`.
     - Sum `amount_paise` in exact integer arithmetic.
     - If `daily_total_paise > 100_000_000`, emit a `DAILY_CASH` `CTRRecord` with `trigger_date = txn_date` and ordered `evidence_txn_ids`.
2. **Monthly Integrally Connected Cash Trigger (`CTRTriggerType.MONTHLY_INTEGRALLY_CONNECTED`):**
   - For each `account_id` within the exact calendar month `report_month` (`YYYY-MM`, strictly bounded by 1st to last day of that month — never spanning across month boundaries):
     - Collect qualifying `CASH` transactions sorted chronologically (`DEC-005` isolates the integrally-connected predicate so exact criteria can be refined cleanly in Week 2).
     - If `len(txns) >= 2` and `monthly_total_paise > 100_000_000` (and not already wholly identical to a single-day `DAILY_CASH` record), emit a `MONTHLY_INTEGRALLY_CONNECTED` `CTRRecord` with `trigger_date = txns[-1].txn_date`.

### 4.3 Filing Due Date Calculation (15th of Following Month)
- For `report_month = YYYY-MM`:
  - If `month < 12`: `filing_due_date = date(year, month + 1, 15)`.
  - If `month == 12`: `filing_due_date = date(year + 1, 1, 15)` (handles December -> January year rollover cleanly).
- Example: `2026-01` -> `2026-02-15`; `2026-12` -> `2027-01-15`.

---

## 5. Viva Preparation — Key Questions & Answers

- **Q: Walk me through what happens if an analyst tries to transition a case directly from `OPEN` to `STR_FILED`.**
  - *A:* `VALID_CASE_TRANSITIONS[CaseStatus.OPEN]` only permits `{CaseStatus.UNDER_REVIEW}`. `case_manager.transition_case()` rejects the request with `InvalidCaseTransitionError`, preserves `status = 'OPEN'`, and logs a `REJECTED` row in `case_actions` with the exact reason.
- **Q: How does your system handle a PRIORITY case opened on Friday when Saturday is a bank working day?**
  - *A:* `working_calendar.add_working_days(friday, 1)` advances to Saturday, queries `working_calendar`, sees `is_working_day = 1` (`WORKING_SATURDAY`), increments the count to `1`, and returns Saturday as `review_due_date`. If Saturday were a weekend holiday (`is_working_day = 0`), it would skip Saturday and Sunday and return Monday.
- **Q: Why must STR filing update `str_records`, `cases`, `case_actions`, and `customers` in one atomic SQLite transaction?**
  - *A:* If an error occurred halfway through (for example, `str_records` was inserted but `customers.str_priority_until` was not updated), future alerts for that customer would fail to receive BR-11 `PRIORITY` status. Wrapping all 4 updates in a single transaction guarantees all-or-nothing consistency.
- **Q: What is the difference between a single Rs 10,00,000 cash deposit and a Rs 10,00,001 cash deposit under BR-01?**
  - *A:* BR-01 specifies strictly greater than Rs 10 lakh (`> 100,000,000` paise). Rs 10,00,000 produces zero CTRs (and is even blocked by SQLite's `CHECK (total_cash_amount_paise > 100000000)` constraint), whereas Rs 10,00,001 triggers a `DAILY_CASH` CTR due on the 15th of the following month.
