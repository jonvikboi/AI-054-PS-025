# Scoring Logic, Suppression and Precedence — AI-054 / PS-025

- **Owner:** Karthik Rajeev (2462096)
- **Modules:** `src/scoring/risk.py`, `src/scoring/suppression.py`, `src/scoring/engine.py`
- **Contract:** Implements `AMLEngineProtocol` from `src/common/interfaces.py`.

---

## 1. Score values

| Item | Score |
| --- | ---: |
| BR-02 structuring base | 40 |
| BR-02 multi-branch bonus | +20 |
| BR-03 velocity above 3x | 30 |
| BR-03 velocity above 5x | 50 |
| BR-04 rapid movement base | 35 |
| BR-04 matching counterparty bonus | +25 |
| BR-05 dormant reactivation | 30 |
| BR-06 PEP single transaction rule | 20 |
| BR-06 PEP alert adder | +20 |
| BR-07 expired KYC rule | 15 |
| BR-07 expired KYC alert adder | +10 |
| BR-09 suppression merge bonus | +5 per merge |
| BR-09 suppression bonus cap | +20 cumulative per case |

If several rules fire for the same customer on an evaluation date, their raw scores are summed into one combined alert (`base_score`). `primary_rule_code` is the highest raw-score rule; ties use fixed order BR-02, BR-03, BR-04, BR-05, BR-06, BR-07.

## 2. Risk multipliers (BR-08)

| Customer risk rating | Multiplier |
| --- | ---: |
| HIGH | 1.5 |
| MEDIUM | 1.0 |
| LOW | 0.8 |

## 3. Thresholds

- **General alert threshold:** `final_score >= 50.0` creates an alert.
- **BR-06 / BR-07 independent-alert interpretation:** when the PEP single-transaction trigger (BR-06) or expired-KYC credit trigger (BR-07) fires, the engine emits an alert even if its risk-weighted final score is below 50.0. The calculated score is preserved; the override does not add points. This follows the assignment wording that these rules independently generate alerts, but should be confirmed with the instructor because it is an exception to the general BR-08 threshold.
- **PRIORITY threshold:** `final_score >= 70.0` gives `AlertPriority.PRIORITY`.
- **BR-11 override:** If `get_str_priority_status(customer_id, evaluation_date).is_priority_active` is true, every qualifying alert gets `PRIORITY` and `str_priority_override = True`, even when `final_score < 70.0`.

## 4. Exact order of operations (BR-12, DEC-015)

1. Evaluate BR-02 to BR-07 through `AMLReadRepository`.
2. Sum all fired rule raw scores into `base_score`.
3. Compute `pep_adder` (`20` if `customer.has_pep_treatment`, else `0`).
4. Compute `kyc_adder` (`10` if `evaluation_date > customer.kyc_expiry_date`, else `0`).
5. Compute `pre_multiplier_score = base_score + pep_adder + kyc_adder`.
6. Apply the customer risk multiplier: `weighted_score = pre_multiplier_score * risk_multiplier`.
7. Check BR-09 suppression for the same customer and `primary_rule_code` within 7 days inclusive of the prior alert date, when the prior alert's case is open (`OPEN`, `UNDER_REVIEW`, `ESCALATED`).
8. If suppressed, `suppression_bonus = min(5, 20 - case.suppression_bonus_applied)`, never below 0. Otherwise `suppression_bonus = 0`.
9. Compute `final_score = weighted_score + suppression_bonus`.
10. Emit an alert when `final_score >= 50.0`, or when BR-06 / BR-07 has independently fired as specified above. The independent-rule exception does not change the calculated score.
11. Set `PRIORITY` when `final_score >= 70.0` or the BR-11 STR priority override is active.

Suppressed merge alerts are marked `is_suppressed_merge = True`, set `merged_into_alert_id` to the prior alert, and set `case_id` to the open case. A prior alert whose case is terminal does not suppress; a new alert is created (DEC-015). At the +20 cap, later repeats are still suppressed (merged) with `suppression_bonus = 0`.

## 5. Decimal precision and rounding policy

- All scores use Python `decimal.Decimal`. Money uses integer paise.
- No floating-point arithmetic is used for scores.
- No rounding or quantization is applied. Input rule scores, adders, and bonuses are integers, so exact products have at most one decimal place.
- Threshold comparisons use exact `Decimal` comparison: `>= Decimal("50.0")`, `>= Decimal("70.0")`.
- Decimal helper functions accept `Decimal`, `int`, or numeric `str` and convert via `Decimal(str(value))`.

## 6. Suppression boundaries (BR-09, DEC-008)

- Window: `0 <= (evaluation_date - prior_alert_date).days <= 7`. Exactly 7 days is suppressed; 8 days is not.
- Same customer and same `primary_rule_code` only.
- Reference alert: the most recent prior alert for that customer and rule in the window.
- The case's `suppression_bonus_applied` limits cumulative bonus to 20.

## 7. Evidence ordering (BR-12)

- Each `RuleResult.evidence_txn_ids` is de-duplicated and sorted by `(txn_timestamp ASC, txn_id ASC)`.
- `Alert.evidence` uses the same chronological order with `evidence_order` starting at 1. If the same transaction supports several rules, it appears once and keeps the first rule code in fixed BR-02..BR-07 order.
- `alert_id` is deterministic: `ALT-{evaluation_date ISO}-{customer_id}-{primary_rule_code}`.

## 8. Worked examples

1. **LOW-risk exact threshold:** pre-multiplier score `62.5`, multiplier `0.8` -> `Decimal("62.5") * Decimal("0.8") = Decimal("50.0")` -> alert, `NORMAL`.
2. **MEDIUM-risk benefit of PEP adder:** BR-03 velocity raw `30`, PEP adder `20`, no KYC adder, multiplier `1.0` -> `50.0` -> alert, `NORMAL`.
3. **MEDIUM-risk PRIORITY:** BR-02 base `40` (single branch) + BR-03 velocity `30` -> `70` -> `PRIORITY`.
4. **BR-04 with counterparty match:** `35 + 25 = 60` raw; HIGH multiplier -> `90.0`.
5. **Multiple merges:** open case bonus starts at 0. Five suppressed merges produce alert bonuses `[5, 5, 5, 5, 0]` and cumulative case `suppression_bonus_applied = 20`.
6. **KYC adder on a combined structuring and expired-KYC alert:** BR-02 `40` + BR-07 `15` + KYC adder `10` = `65`, MEDIUM `x1.0` -> `65.0`.
