# Module Ownership & Collaboration Contract — AI-054 / PS-025

- **Team Members:**
  - **Joshua Zachary Jose (2462093)** — Data Management, Backend Persistence, Case Management, SLA, Compliance Reporting & Orchestration
  - **Karthik Rajeev (2462096)** — AML Detection Rules, Risk Scoring, Suppression Logic & Evidence Identification
- **Integration Branch:** `main`
- **Feature Branches:**
  - Joshua: `feature/joshua-data-management`
  - Karthik: `feature/karthik-aml-engine`

---

## 1. File & Package Ownership Matrix

| Path / Module | Owner | Responsibility | Business Rules |
| --- | --- | --- | --- |
| `database/schema.sql` | **Joshua** (Joint review) | Authoritative SQLite DDL, constraints, indexes, triggers | All (BR-01..BR-12) |
| `src/common/constants.py` | **Joint Contract** (Drafted by Joshua) | Shared enums, exact paise thresholds, Decimal weights, SLA constants | All (BR-01..BR-12) |
| `src/common/models.py` | **Joint Contract** (Drafted by Joshua) | Immutable dataclasses for all 12 domain entities & DTOs | All (BR-01..BR-12) |
| `src/common/interfaces.py` | **Joint Contract** (Drafted by Joshua) | `AMLReadRepository`, `AMLWriteRepository`, `AMLEngineProtocol`, exceptions | All (BR-01..BR-12) |
| `src/data_management/database.py` | **Joshua** | SQLite connection helper (`PRAGMA foreign_keys = ON`), schema init | Persistence |
| `src/data_management/validator.py` | **Joshua** | Schema/type/range/date/FK validation & structured error collection | Data Integrity |
| `src/data_management/customer_manager.py` | **Joshua** | Customer & account registration, duplicate handling | Master Data |
| `src/data_management/transaction_ingestion.py` | **Joshua** | Daily transaction CSV ingestion, interest normalization, idempotency | Ingestion / BR-05 prep |
| `src/data_management/repository.py` | **Joshua** | Concrete SQLite implementation of `AMLReadRepository` & `AMLWriteRepository` | Persistence & Queries |
| `src/case_management/working_calendar.py` | **Joshua** | Working-day calendar import & working-day date arithmetic | BR-10, BR-11 |
| `src/case_management/sla_manager.py` | **Joshua** | Review & STR working-day deadline calculation and breach logging | BR-10, BR-11 |
| `src/case_management/case_manager.py` | **Joshua** | Case creation, alert aggregation, transition guard, STR filing & tagging | BR-09 (persist), BR-10, BR-11 |
| `src/reporting/ctr_report.py` | **Joshua** | Daily & monthly integrally connected CTR calculation (due 15th next month) | BR-01 |
| `src/reporting/str_report.py` | **Joshua** | STR report record preparation & formatting | BR-11 |
| `src/reporting/report_generator.py` | **Joshua** | Deterministic output files: alert log, case register, CTR, STR | All Reporting |
| `src/main.py` | **Joshua** | Command-file CLI driver wiring ingestion -> engine -> cases -> reports | End-to-End Pipeline |
| `src/rules/*` | **Karthik** | Detection rules: Structuring, Velocity, Rapid Movement, Dormancy, PEP, KYC | BR-02 to BR-07 |
| `src/scoring/*` | **Karthik** | Risk weighting, suppression logic, precedence pipeline, evidence sorting | BR-08, BR-09, BR-12 |
| `tests/test_data/*` | **Joshua** | Persistence, validation, ingestion, calendar & historical query tests | Joshua Scope |
| `tests/test_cases/*` | **Joshua** | Case transitions, working-day SLAs, STR irreversibility & 6-month tag tests | BR-10, BR-11 |
| `tests/test_reports/*` | **Joshua** | CTR thresholds, STR formatting & deterministic output ordering tests | BR-01, Reporting |
| `tests/test_rules/*` | **Karthik** | Rule detection, risk weighting, suppression & edge-case unit tests | BR-02 to BR-09, BR-12 |
| `tests/test_integration/*` | **Joint** | Full pipeline tests combining Joshua's backend & Karthik's AML engine | All (BR-01..BR-12) |

---

## 2. Boundary & Persistence Ownership Rules

1. **Single Persistence Writer:** Only Joshua's `src/data_management/repository.py` opens SQLite connections and executes SQL statements.
2. **Engine Read-Only Dependency:** Karthik's AML engine implements `AMLEngineProtocol` and receives `AMLReadRepository` via dependency injection. It reads customers, accounts, chronological transactions, prior alerts, open cases, and active STR priority status through that interface and returns immutable `EvaluationResult` objects.
3. **Independent Testing Without Blocking:**
   - Joshua tests Week 2 & Week 3 backend modules using a **mock/stub `AMLEngineProtocol`** returning synthetic `Alert` objects — zero dependency on Karthik finishing `src/rules/` first.
   - Karthik tests `src/rules/` and `src/scoring/` using an **in-memory fake `AMLReadRepository`** — zero dependency on SQLite or CSV ingestion.
4. **No Silent Contract Drift:** Neither teammate may unilaterally rename fields, change enum values, or alter method signatures in `src/common/` or `database/schema.sql`. Contract updates require a PR/review between both teammates and an accompanying entry in `docs/decision_log.md`.

---

## 3. Data Flow Across Ownership Boundary

```mermaid
flowchart LR
    CSV["Input CSV & Command Files"] --> ING["Joshua: Validator & Ingestion"]
    ING --> REPO["Joshua: SQLite Repository (AMLWriteRepository)"]
    REPO -- "AMLReadRepository (Read-Only)" --> ENG["Karthik: AML Engine (BR-02..BR-09, BR-12)"]
    ENG -- "EvaluationResult (Alerts + RuleResults + Evidence)" --> CASE["Joshua: Case, SLA & STR Manager (BR-10, BR-11)"]
    CASE --> REPO
    REPO --> REP["Joshua: CTR (BR-01), STR, Alert Log & Case Register"]
    REP --> OUT["Deterministic Output Files"]
```

---

## 4. Git Collaboration & Conflict-Prevention Rules

- Each teammate works strictly on their assigned feature branch (`feature/joshua-data-management` and `feature/karthik-aml-engine`).
- Do **not** modify files inside the other teammate's owned directories (`src/rules/`, `src/scoring/`, `tests/test_rules/` for Joshua; `src/data_management/`, `src/case_management/`, `src/reporting/` for Karthik) without explicit permission.
- Merge shared contract changes (`src/common/`, `database/schema.sql`) into `main` early (end of Week 1 / start of Week 2) so both branches rebase cleanly on the same contracts.
- Never commit runtime `.db` files, `.venv/`, `__pycache__/`, generated `output/*` files, or private local notes.
