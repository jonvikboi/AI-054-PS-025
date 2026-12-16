# AML Business Rules (BR-02 to BR-07) — AI-054 / PS-025

- **Owner:** Karthik Rajeev (2462096)
- **Scope:** Detection rules in `src/rules/`, risk weighting in `src/scoring/`, and the main `AMLEngine` in `src/scoring/engine.py`.
- **Shared contracts:** Uses `src/common/constants.py`, `src/common/models.py`, and `src/common/interfaces.py` without modification.
- **Persistence boundary:** Rules only call `AMLReadRepository`. They do not open SQLite connections, write SQL, or persist alerts or cases.

All monetary thresholds are in exact integer paise (`1 INR = 100 paise`). All scores use `decimal.Decimal`. All rules return `RuleResult` or `None`. Evidence transaction IDs are ordered by `(txn_timestamp ASC, txn_id ASC)`.

---

## BR-02 — Structuring detection

- **Module:** `src/rules/structuring.py`
- **Detection condition:**
  - `txn_type == CREDIT` and `channel == CASH`.
  - Each deposit amount is inclusive in `[90_000_000, 99_999_900]` paise (Rs 9,00,000 to Rs 9,99,999).
  - At least 3 qualifying deposits fall within one rolling 7-day window.
  - DEC-008 interpretation: seven inclusive calendar days, so `(last_date - first_date).days <= 6`.
- **Inputs:** Customer transactions up to `evaluation_date`; customer accounts for branch fallback.
- **Scoring:** Base `40`; add `20` when qualifying deposits touch 2 or more distinct branches (`txn.branch_code`, else `account.branch_code`). Raw score is `40` or `60`.
- **Boundary behavior:** Exactly Rs 9,00,000 and Rs 9,99,999 qualify. Exactly Rs 10,00,000 does not qualify. A first-to-third deposit gap of 6 days triggers; a gap of 7 days does not.
- **Evidence:** All qualifying deposits in every qualifying 7-day window, de-duplicated and chronological.
- **Unresolved:** DEC-008 leaves `delta <= 6` versus `delta <= 7` provisional. The implementation uses `delta <= 6` (7 inclusive days) and isolates the window check for easy change.

## BR-03 — Velocity detection

- **Module:** `src/rules/velocity.py`
- **Detection condition:**
  - Aggregate `CREDIT` transactions per account over the rolling 30-day window `[evaluation_date - 29 days, evaluation_date]`.
  - Expected monthly turnover: account override if present, else customer value.
  - If `(evaluation_date - account.open_date).days < 90`, replace expected turnover with `20_000_000` paise (Rs 2,00,000).
  - Trigger when total credits are strictly greater than `5 x expected` (score 50) or strictly greater than `3 x expected` (score 30).
- **Scoring:** `30` for more than 3x; `50` for more than 5x.
- **Boundary behavior:** Exactly 3x and exactly 5x do not cross the next threshold. Exactly 5x still scores `30` because it is above 3x. An account exactly 90 days old uses normal turnover. Window start date is inclusive; one day earlier is excluded.
- **Evidence:** All credit transactions in the qualifying window for the highest-scoring triggering account(s).
- **Assumption:** The 30-day window has 30 inclusive calendar days ending on `evaluation_date`.

## BR-04 — Rapid movement detection

- **Module:** `src/rules/rapid_movement.py`
- **Detection condition:**
  - Consider each `CREDIT` transaction strictly above `20_000_000` paise (Rs 2,00,000) on or before `evaluation_date`.
  - Query outward `DEBIT` transactions on the same account with timestamps in `[credit_timestamp, credit_timestamp + 48 hours]`.
  - Trigger when total outward debits are at least 80% of the credit amount (`total_out >= credit * Decimal("0.80")`).
- **Scoring:** Base `35`; add `25` when any qualifying outward debit matches the inward counterparty. Match uses `counterparty_id` when both sides have IDs; otherwise uses trimmed, case-insensitive `counterparty_name`.
- **Boundary behavior:** A debit exactly 48 hours after the credit counts; 48 hours and 1 second does not. Exactly 80% counts; below 80% does not. Exactly Rs 2,00,000 credit does not qualify.
- **Evidence:** Inward credit and all outward debits in the 48-hour window, chronological.
- **Unresolved:** Counterparty-name fallback is an implementation convenience. The schema index and provisional format focus on `counterparty_id`.

## BR-05 — Dormant account activity

- **Module:** `src/rules/dormant_activity.py`
- **Detection condition:**
  - For each account, use the 30-day window `[evaluation_date - 29 days, evaluation_date]`.
  - Qualifying activity excludes bank interest: `is_bank_interest == True` or `channel == INTEREST` (DEC-010).
  - Total qualifying activity (credits and debits) in the window must be strictly above `50_000_000` paise (Rs 5,00,000).
  - Find the first qualifying transaction in the window. Find the last qualifying transaction strictly before that date through `get_last_qualifying_transaction_before`. If none exists, use the account `open_date`.
  - The account is dormant when the first new activity date is on or after `reference_date + 12 calendar months`. Month-end dates are clamped safely with `calendar.monthrange`.
- **Scoring:** `30`.
- **Boundary behavior:** Activity exactly Rs 5,00,000 does not trigger. Exactly 12 calendar months of inactivity counts as dormant. Interest-only credits never count as normal activity or reactivation.
- **Evidence:** All qualifying transactions in the 30-day window, chronological.
- **Assumption:** "Aggregate activity" means the sum of all non-interest transaction amounts (credits + debits). "12 months" means 12 calendar months. If no prior qualifying transaction exists, account age is measured from `open_date`.

## BR-06 — PEP detection

- **Module:** `src/rules/pep.py`
- **Detection condition:**
  - PEP treatment applies through `Customer.has_pep_treatment` (`is_pep`, `is_pep_family`, or `related_pep_customer_id`).
  - Any transaction up to `evaluation_date` strictly above `50_000_000` paise (Rs 5,00,000) triggers rule BR-06.
- **Scoring:** Rule raw score `20`. Separately, the scoring engine adds the `+20` PEP adder to every alert for a customer with PEP treatment (BR-06 / BR-08).
- **Boundary behavior:** Exactly Rs 5,00,000 does not trigger. Family-member flags and linked PEP customer IDs receive the same treatment.
- **Evidence:** All transactions strictly above Rs 5,00,000, chronological.
- **Unresolved:** The specification says a PEP transaction above Rs 5,00,000 "generates an alert with a score of 20" while also saying a PEP customer gets `+20` on every alert. The implementation treats the rule score as 20 and still applies the universal PEP adder, following BR-12 order. The normal alert threshold still applies.

## BR-07 — KYC expiry detection

- **Module:** `src/rules/kyc_expiry.py`
- **Detection condition:**
  - Any `CREDIT` transaction up to `evaluation_date` strictly above `10_000_000` paise (Rs 1,00,000) where `txn_date > customer.kyc_expiry_date`.
  - DEC-009: KYC is valid on the expiry date and expired only strictly after it.
- **Scoring:** Rule raw score `15`. Separately, the scoring engine adds the `+10` KYC adder to every alert when `evaluation_date > customer.kyc_expiry_date`.
- **Boundary behavior:** A transaction on the KYC expiry date does not trigger BR-07 and does not get the KYC adder. A transaction one day after expiry triggers. Exactly Rs 1,00,000 does not trigger.
- **Evidence:** All qualifying credit transactions, chronological.
- **Unresolved:** Like BR-06, the universal KYC adder is applied to every alert, including alerts triggered by BR-07 itself, following the literal rule and BR-12 order.

---

## Assumptions and open questions

1. **DEC-008 (BR-02 window):** Implemented as 7 inclusive calendar days (`delta <= 6`). BR-09 suppression uses 7-day difference (`delta <= 7`) as stated in DEC-008. Confirm with instructor.
2. **DEC-008 (BR-09 reference alert):** The engine compares against the most recent prior alert for the same primary rule within 7 days.
3. **BR-03 window:** Implemented as 30 inclusive calendar days ending on `evaluation_date`. No explicit DEC entry exists for this boundary.
4. **BR-05 activity definition:** Sum of all non-interest credits and debits. Confirm whether only credits should count.
5. **BR-06/BR-07 standalone rule plus universal adder:** Implemented literally; this can add the PEP/KYC adder to alerts where that same rule fired. Confirm whether an exemption is intended.
6. **Single-transaction rules across history:** BR-06 and BR-07 scan history up to `evaluation_date`. Daily orchestration should pass only customers with new activity (DEC-014), and BR-09 suppresses repeats.
7. **Multiple accounts:** BR-03 picks the highest score among triggering accounts; BR-05 and BR-02 combine qualifying activity across accounts. BR-04 evaluates each credit on its own account.
